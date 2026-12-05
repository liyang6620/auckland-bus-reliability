"""Databricks Auto Loader entry point for the shared bronze contract."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import time
import zipfile
from dataclasses import asdict
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from aklbus.core.parsing import decode_combined_feed

SOURCE = Path("/Volumes/workspace/akl_bus_landing/realtime/raw")
PROCESSING = SOURCE / "bronze_queue"
CHECKPOINT = "/Volumes/workspace/akl_bus_landing/realtime/checkpoints/bronze-v4"
CONFIG = "/Volumes/workspace/akl_bus_landing/realtime/config/trip_metadata.json"
TARGET = "workspace.akl_bus_bronze.stop_updates"
REGISTRY = "workspace.akl_bus_bronze.ingested_archives"
DEFAULT_MAX_ARCHIVES_PER_RUN = 6
PROFILE = Path("/Volumes/workspace/akl_bus_landing/realtime/state/bronze_profile")
ARCHIVE_PATTERN = re.compile(r"(hourly/\d{4}/\d{2}/\d{2}/\d{2}\.zip)$")
BOOTSTRAP_KEY = "__historical_max_archive__"


def archive_key(path: str) -> str:
    """Use the hour, independent of whether the file is in landing or the queue."""
    match = ARCHIVE_PATTERN.search(path)
    if not match:
        raise ValueError("unexpected hourly archive path")
    return match.group(1)


def pending_archive_count(source: Path) -> int:
    """Include both unstaged and queued hourly packages in the landing backlog."""
    return sum(path.is_file() for path in source.rglob("*.zip"))


def needs_fallback_scan(status: str | None, key: str, historical_max_key: str) -> bool:
    if status not in (None, "PENDING", "COMMITTED"):
        raise ValueError("invalid archive registry status")
    return status == "PENDING" or (status is None and key <= historical_max_key)


def upsert_registry(spark: SparkSession, key: str, status: str) -> None:
    spark.createDataFrame([(key, status)], ["archive_key", "status"]).createOrReplaceTempView(
        "aklbus_archive_status"
    )
    spark.sql(
        f"""MERGE INTO {REGISTRY} AS target USING aklbus_archive_status AS source
        ON target.archive_key = source.archive_key
        WHEN MATCHED THEN UPDATE SET status = source.status
        WHEN NOT MATCHED THEN INSERT (archive_key, status)
        VALUES (source.archive_key, source.status)"""
    )


def bootstrap_registry(spark: SparkSession) -> str:
    """One historical scan records the highest hour already present in bronze."""
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {REGISTRY} "
        "(archive_key STRING, status STRING) USING DELTA"
    )
    marker = (
        spark.table(REGISTRY)
        .where(F.col("archive_key") == BOOTSTRAP_KEY)
        .select("status")
        .first()
    )
    if marker:
        return str(marker.status)
    maximum = (
        spark.table(TARGET)
        .select(F.max(F.regexp_extract("adapter_source_path", ARCHIVE_PATTERN.pattern, 1)))
        .first()[0]
        if spark.catalog.tableExists(TARGET)
        else ""
    ) or ""
    upsert_registry(spark, BOOTSTRAP_KEY, maximum)
    print(json.dumps({"bronze_registry_bootstrapped": True}))
    return maximum


def stage_archives(source: Path, processing: Path, limit: int) -> int:
    """Freeze at most `limit` oldest archives for this availableNow run."""
    if limit < 1:
        raise ValueError("max_archives_per_run must be positive")
    processing.mkdir(parents=True, exist_ok=True)
    staged = sorted(path for path in processing.rglob("*.zip") if path.is_file())
    if len(staged) > limit:
        raise RuntimeError("previous bronze queue exceeds max_archives_per_run")
    for path in sorted(source.rglob("*.zip")):
        if len(staged) >= limit:
            break
        if not path.is_file() or path.is_relative_to(processing):
            continue
        destination = processing / path.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise RuntimeError("bronze queue destination already exists")
        path.replace(destination)
        staged.append(destination)
    return len(staged)


def clean_staged(processing: Path) -> int:
    """Remove landing files only after the streaming checkpoint commits."""
    removed = 0
    for path in processing.rglob("*.zip"):
        path.unlink()
        removed += 1
    return removed


def record_profile(source_path: str, values: dict[str, object]) -> None:
    """Keep per-archive timing evidence outside logs and repository files."""
    PROFILE.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(source_path.encode()).hexdigest()[:24]
    destination = PROFILE / f"{digest}.json"
    temporary = PROFILE / f".{digest}.tmp"
    temporary.write_text(json.dumps(values, sort_keys=True), encoding="utf-8")
    os.replace(temporary, destination)


def write_batch(batch, batch_id: int, historical_max_key: str) -> None:  # noqa: ANN001
    trip_metadata = {}
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as handle:
            trip_metadata = {
                trip_id: (value["route_id"], int(value["direction_id"]))
                for trip_id, value in json.load(handle).items()
            }
    for source in batch.select("path", "content", "modificationTime").toLocalIterator():
        started = time.monotonic()
        key = archive_key(str(source.path))
        status_row = (
            batch.sparkSession.table(REGISTRY)
            .where(F.col("archive_key") == key)
            .select("status")
            .first()
        )
        status = str(status_row.status) if status_row else None
        if status == "COMMITTED":
            try:
                record_profile(str(source.path), {
                    "already_committed": True,
                    "registry_lookup_seconds": round(time.monotonic() - started, 3),
                })
            except OSError:
                print("bronze_profile_write_unavailable")
            print(json.dumps({"bronze_archive_skipped_committed": True,
                              "elapsed_seconds": round(time.monotonic() - started, 3)}))
            continue
        lookup_done = time.monotonic()
        # A PENDING record means a prior attempt may have committed bronze before
        # it could mark the registry COMMITTED. Historical hours also need a
        # one-time fallback check because the registry did not exist then.
        must_scan = needs_fallback_scan(status, key, historical_max_key)
        existing = False
        if must_scan:
            existing = (
                batch.sparkSession.table(TARGET)
                .where(F.col("adapter_source_path").endswith("/" + key))
                .limit(1)
                .count()
                > 0
            )
        fallback_done = time.monotonic()
        if existing:
            upsert_registry(batch.sparkSession, key, "COMMITTED")
            print(json.dumps({"bronze_archive_skipped_committed": True,
                              "fallback_scan_seconds": round(fallback_done - lookup_done, 3)}))
            continue
        if status is None:
            # PENDING is committed before any bronze write. A crash after bronze
            # append always enters the fallback scan on retry.
            upsert_registry(batch.sparkSession, key, "PENDING")
        checked_at = time.monotonic()
        rows: list[dict[str, object]] = []
        with zipfile.ZipFile(io.BytesIO(bytes(source.content))) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            for member in manifest["members"]:
                compressed = archive.read(member["name"])
                snapshot = decode_combined_feed(
                    gzip.decompress(compressed), trip_metadata=trip_metadata
                )
                for update in snapshot.updates:
                    rows.append(
                        {
                            "feed_timestamp": snapshot.feed_timestamp,
                            "captured_at": snapshot.captured_at,
                            **asdict(update),
                            "adapter_source_path": source.path,
                            "adapter_member_name": member["name"],
                            "adapter_batch_id": batch_id,
                            "adapter_modification_time": source.modificationTime,
                        }
                    )
        parsed_at = time.monotonic()
        if rows:
            (
                batch.sparkSession.createDataFrame(rows)
                .write.mode("append")
                .option("mergeSchema", "true")
                .saveAsTable(TARGET)
            )
        written_at = time.monotonic()
        upsert_registry(batch.sparkSession, key, "COMMITTED")
        timings = {"bronze_archive_rows": len(rows),
                   "registry_lookup_seconds": round(lookup_done - started, 3),
                   "fallback_scan_seconds": round(fallback_done - lookup_done, 3),
                   "registry_pending_seconds": round(checked_at - fallback_done, 3),
                   "parse_seconds": round(parsed_at - checked_at, 3),
                   "delta_write_seconds": round(written_at - parsed_at, 3),
                   "registry_commit_seconds": round(time.monotonic() - written_at, 3)}
        try:
            record_profile(str(source.path), timings)
        except OSError:
            print("bronze_profile_write_unavailable")
        print(json.dumps(timings))


def main(max_archives_per_run: int = DEFAULT_MAX_ARCHIVES_PER_RUN) -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_bronze")
    historical_max_key = bootstrap_registry(spark)
    landing_before = pending_archive_count(SOURCE)
    staged = stage_archives(SOURCE, PROCESSING, max_archives_per_run)
    print(json.dumps({"bronze_archives_staged": staged,
                      "max_archives_per_run": max_archives_per_run,
                      "landing_archives_before": landing_before}))
    if not staged:
        return
    try:
        before = (
            spark.sql(f"DESCRIBE DETAIL {TARGET}").first()
            if spark.catalog.tableExists(TARGET)
            else None
        )
    except Exception:  # noqa: BLE001
        before = None
    query = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "binaryFile")
        .option("cloudFiles.maxFilesPerTrigger", 1)
        .option("pathGlobFilter", "*.zip")
        .load(str(PROCESSING))
        .writeStream.foreachBatch(
            lambda batch, batch_id: write_batch(batch, batch_id, historical_max_key)
        )
        .option("checkpointLocation", CHECKPOINT)
        .trigger(availableNow=True)
        .start()
    )
    query.awaitTermination()
    removed = clean_staged(PROCESSING)
    print(json.dumps({"bronze_archives_completed": removed,
                      "landing_archives_after": pending_archive_count(SOURCE)}))
    try:
        after = spark.sql(f"DESCRIBE DETAIL {TARGET}").first()
        print(json.dumps({"bronze_delta_files_before": int(before.numFiles) if before else 0,
                          "bronze_delta_files_after": int(after.numFiles),
                          "bronze_delta_bytes_after": int(after.sizeInBytes)}))
    except Exception:  # noqa: BLE001
        print("bronze_delta_detail_unavailable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-archives-per-run", type=int,
                        default=DEFAULT_MAX_ARCHIVES_PER_RUN)
    args = parser.parse_args()
    main(max_archives_per_run=args.max_archives_per_run)
