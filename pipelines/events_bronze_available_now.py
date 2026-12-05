"""Auto Loader availableNow ingestion of compact hourly event files."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from aklbus.adapters.event_file import parse_event_file

SOURCE = Path("/Volumes/workspace/akl_bus_landing/realtime/events/hourly")
PROCESSING = SOURCE / "bronze_queue"
CHECKPOINT = "/Volumes/workspace/akl_bus_landing/realtime/checkpoints/event-bronze-v1"
TARGET = "workspace.akl_bus_bronze.hourly_events"
REGISTRY = "workspace.akl_bus_bronze.ingested_event_files"
HOUR_PATTERN = re.compile(
    r"/events/hourly/(?:bronze_queue/)?(\d{4})/(\d{2})/(\d{2})/(\d{2})\.jsonl\.gz$"
)


def source_hour(path: str) -> str:
    match = HOUR_PATTERN.search(path)
    if not match:
        raise ValueError("unexpected event-file path")
    return "".join(match.groups())


def stage_files(limit: int) -> tuple[int, int]:
    if limit < 1:
        raise ValueError("max_event_files_per_run must be positive")
    PROCESSING.mkdir(parents=True, exist_ok=True)
    before = sum(path.is_file() for path in SOURCE.rglob("*.jsonl.gz"))
    staged = sorted(path for path in PROCESSING.rglob("*.jsonl.gz") if path.is_file())
    if len(staged) > limit:
        raise RuntimeError("existing event queue exceeds the per-run limit")
    for path in sorted(SOURCE.rglob("*.jsonl.gz")):
        if len(staged) >= limit:
            break
        if not path.is_file() or path.is_relative_to(PROCESSING):
            continue
        destination = PROCESSING / path.relative_to(SOURCE)
        destination.parent.mkdir(parents=True, exist_ok=True)
        path.replace(destination)
        staged.append(destination)
    return before, len(staged)


def set_registry(spark: SparkSession, hour: str, status: str) -> None:
    spark.createDataFrame([(hour, status)], ["source_hour", "status"]).createOrReplaceTempView(
        "aklbus_event_registry_update"
    )
    spark.sql(
        f"""MERGE INTO {REGISTRY} AS target USING aklbus_event_registry_update AS source
        ON target.source_hour = source.source_hour
        WHEN MATCHED THEN UPDATE SET status = source.status
        WHEN NOT MATCHED THEN INSERT (source_hour, status)
        VALUES (source.source_hour, source.status)"""
    )


def write_batch(batch, batch_id: int) -> None:  # noqa: ANN001
    spark = batch.sparkSession
    for source in batch.select("path", "content").toLocalIterator():
        hour = source_hour(str(source.path))
        row = spark.table(REGISTRY).where(F.col("source_hour") == hour).select("status").first()
        status = str(row.status) if row else None
        if status == "COMMITTED":
            continue
        if status == "PENDING":
            existing = spark.table(TARGET).where(F.col("source_hour") == hour).limit(1).count()
            if existing:
                set_registry(spark, hour, "COMMITTED")
                continue
        event_file = parse_event_file(bytes(source.content), hour)
        set_registry(spark, hour, "PENDING")
        rows = []
        for kind, members in (("arrival", event_file.arrivals),
                              ("eligible", event_file.eligible)):
            for index, item in enumerate(members):
                rows.append((hour, kind, json.dumps(item, sort_keys=True,
                                                   separators=(",", ":")), index))
        if rows:
            spark.createDataFrame(
                rows, ["source_hour", "record_type", "payload_json", "record_index"]
            ).write.mode("append").saveAsTable(TARGET)
        set_registry(spark, hour, "COMMITTED")
        print(json.dumps({"event_hour": hour, "source_updates": event_file.update_count,
                          "arrival_rows": len(event_file.arrivals),
                          "eligible_rows": len(event_file.eligible), "batch_id": batch_id}))


def main(max_event_files_per_run: int = 26) -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_bronze")
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {TARGET} "
        "(source_hour STRING, record_type STRING, payload_json STRING, "
        "record_index BIGINT) USING DELTA"
    )
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {REGISTRY} "
        "(source_hour STRING, status STRING) USING DELTA"
    )
    before, staged = stage_files(max_event_files_per_run)
    print(json.dumps({"landing_before": before, "event_files_staged": staged}))
    if not staged:
        return
    query = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "binaryFile")
        .option("cloudFiles.maxFilesPerTrigger", 6)
        .option("pathGlobFilter", "*.jsonl.gz")
        .load(str(PROCESSING))
        .writeStream.foreachBatch(write_batch)
        .option("checkpointLocation", CHECKPOINT)
        .trigger(availableNow=True)
        .start()
    )
    query.awaitTermination()
    removed = 0
    for path in PROCESSING.rglob("*.jsonl.gz"):
        path.unlink()
        removed += 1
    print(json.dumps({"event_files_completed": removed,
                      "landing_after": sum(path.is_file()
                                           for path in SOURCE.rglob("*.jsonl.gz"))}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-event-files-per-run", type=int, default=26)
    args = parser.parse_args()
    main(args.max_event_files_per_run)
