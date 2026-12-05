#!/usr/bin/env python3
"""Run compact-event bronze, silver, gold and site export in local Spark/Delta."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from pyspark.sql import SparkSession

from aklbus.adapters.event_file import parse_event_file
from aklbus.core.contracts import ObservedArrival

DATA = Path(os.environ.get("AKLBUS_DATA_ROOT", "/data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def session() -> SparkSession:
    return (
        SparkSession.builder.appName("aklbus-local-events-available-now")
        .master("local[2]")
        .config("spark.driver.memory", "1792m")
        .config("spark.jars.ivy", str(DATA / "cache/ivy"))
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"
        )
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )


def process_batch(batch, batch_id: int) -> None:  # noqa: ANN001
    spark = batch.sparkSession
    bronze_rows = []
    arrivals = []
    for source in batch.select("path", "content").toLocalIterator():
        hour = Path(source.path).name.removesuffix(".jsonl.gz")
        event = parse_event_file(bytes(source.content), hour)
        for kind, rows in (("arrival", event.arrivals), ("eligible", event.eligible)):
            for index, row in enumerate(rows):
                bronze_rows.append((hour, kind, json.dumps(row, sort_keys=True), index))
                if kind == "arrival":
                    arrivals.append(ObservedArrival(**row))
    if not bronze_rows:
        return
    spark.createDataFrame(
        bronze_rows, ["source_hour", "record_type", "payload_json", "record_index"]
    ).write.format("delta").mode("append").save(str(DATA / "delta/events-bronze"))
    if arrivals:
        spark.createDataFrame([item.as_row() for item in arrivals]).write.format(
            "delta"
        ).mode("append").save(str(DATA / "delta/events-silver"))
    print(json.dumps({"batch_id": batch_id, "bronze_rows": len(bronze_rows),
                      "silver_rows": len(arrivals)}))


def main() -> int:
    spark = session()
    query = (
        spark.readStream.format("binaryFile")
        .schema("path STRING, modificationTime TIMESTAMP, length LONG, content BINARY")
        .option("pathGlobFilter", "*.jsonl.gz")
        .option("maxFilesPerTrigger", 1)
        .load(str(DATA / "events"))
        .writeStream.foreachBatch(process_batch)
        .option("checkpointLocation", str(DATA / "checkpoints/events-local"))
        .trigger(availableNow=True)
        .start()
    )
    query.awaitTermination()
    from scripts.materialize_event_window import materialize

    result = materialize(DATA / "events", DATA / "config",
                         DATA / "site-data/metrics.json", "rolling")
    spark.read.option("multiLine", "true").json(
        str(DATA / "site-data/metrics.json")
    ).write.format("delta").mode(
        "overwrite"
    ).save(str(DATA / "delta/events-gold"))
    (DATA / "site-data/events-gold.sha256").write_text(
        str(result["gold_sha256"]) + "\n", encoding="utf-8"
    )
    print(json.dumps(result))
    spark.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
