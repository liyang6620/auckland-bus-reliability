#!/usr/bin/env python3
"""Run the local binary-file stream once and materialize Delta bronze/silver/gold."""

from __future__ import annotations

import gzip
import json
import os
from dataclasses import asdict
from pathlib import Path
from statistics import median

from pyspark.sql import SparkSession

from aklbus.core.metrics import calculate_gold, percentile
from aklbus.core.normalization import normalized_gold_sha256
from aklbus.core.observed_arrivals import ObservedArrivalTracker
from aklbus.core.parsing import decode_combined_feed

DATA = Path(os.environ.get("AKLBUS_DATA_ROOT", "/data"))


def session() -> SparkSession:
    builder = (
        SparkSession.builder.appName("aklbus-local-available-now")
        .master("local[2]")
        .config("spark.driver.memory", "1792m")
        .config("spark.jars.ivy", str(DATA / "cache/ivy"))
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
        .config("spark.sql.shuffle.partitions", "2")
    )
    return builder.getOrCreate()


def process_batch(batch, batch_id: int) -> None:  # noqa: ANN001
    spark = batch.sparkSession
    # Watched local runs are bounded to two hours. Rebuilding the complete small raw
    # folder preserves arrival state across separate availableNow invocations.
    paths = sorted(str(path) for path in (DATA / "raw").rglob("*.pb.gz"))
    tracker = ObservedArrivalTracker()
    trip_metadata_path = DATA / "config/trip_metadata.json"
    trip_metadata = {}
    if trip_metadata_path.exists():
        trip_metadata = {
            trip_id: (value["route_id"], int(value["direction_id"]))
            for trip_id, value in json.loads(trip_metadata_path.read_text(encoding="utf-8")).items()
        }
    bronze: list[dict[str, object]] = []
    for path in paths:
        local_path = Path(path.removeprefix("file:"))
        snapshot = decode_combined_feed(
            gzip.decompress(local_path.read_bytes()), trip_metadata=trip_metadata
        )
        for item in snapshot.updates:
            bronze.append(
                {
                    "batch_id": batch_id,
                    "feed_timestamp": snapshot.feed_timestamp,
                    "captured_at": snapshot.captured_at,
                    **asdict(item),
                }
            )
        tracker.ingest(snapshot)
    if bronze:
        spark.createDataFrame(bronze).write.format("delta").mode("overwrite").save(
            str(DATA / "delta/bronze")
        )
    silver = [row.as_row() for row in tracker.observed]
    if silver:
        spark.createDataFrame(silver).write.format("delta").mode("overwrite").save(
            str(DATA / "delta/silver")
        )
    eligibility_rows = json.loads((DATA / "config/eligible.json").read_text(encoding="utf-8"))
    eligibility = {
        (row["route_id"], int(row["direction_id"]), row["stop_id"]): int(row["eligible_count"])
        for row in eligibility_rows
    }
    display_names_path = DATA / "config/display_names.json"
    display_names = (
        json.loads(display_names_path.read_text(encoding="utf-8"))
        if display_names_path.exists()
        else {"routes": {}, "stops": {}}
    )
    gold = [
        row.as_row()
        for row in calculate_gold(
            tracker.observed,
            eligibility,
            route_names=display_names["routes"],
            stop_names=display_names["stops"],
            direction_labels={
                (route_id, int(direction_id)): label
                for key, label in display_names.get("directions", {}).items()
                for route_id, direction_id in [key.rsplit("|", 1)]
            },
            platform_codes=display_names.get("platforms", {}),
        )
    ]
    spark.createDataFrame(gold).write.format("delta").mode("overwrite").save(
        str(DATA / "delta/gold")
    )
    site = DATA / "site-data"
    site.mkdir(parents=True, exist_ok=True)
    public_gold = []
    for source in gold:
        row = dict(source)
        insufficient = row["coverage"] < 0.5 or row["observed_count"] < 2
        row["data_status"] = "insufficient observed data" if insufficient else "observed data"
        if insufficient:
            for field in (
                "median_delay_seconds",
                "p90_delay_seconds",
                "median_headway_seconds",
                "p90_headway_seconds",
            ):
                row[field] = None
        public_gold.append(row)
    (site / "metrics.json").write_text(
        json.dumps(public_gold, indent=2), encoding="utf-8"
    )
    primary_delays = [
        row.arrival_delay
        for row in tracker.observed
        if row.source == "trip_update_time_elapsed" and row.confidence == "high"
    ]
    summary = {
        "primary_observed_events": len(primary_delays),
        "delay_p10_seconds": percentile(primary_delays, 0.1),
        "delay_median_seconds": float(median(primary_delays)) if primary_delays else None,
        "delay_p90_seconds": percentile(primary_delays, 0.9),
        "definition": "time-elapsed, high-confidence observed arrivals only",
    }
    (site / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    (site / "gold.sha256").write_text(normalized_gold_sha256(gold) + "\n", encoding="utf-8")


def main() -> int:
    spark = session()
    query = (
        spark.readStream.format("binaryFile")
        .schema("path STRING, modificationTime TIMESTAMP, length LONG, content BINARY")
        .option("pathGlobFilter", "*.pb.gz")
        .option("recursiveFileLookup", "true")
        .load(str(DATA / "raw"))
        .writeStream.foreachBatch(process_batch)
        .option("checkpointLocation", str(DATA / "checkpoints/raw"))
        .trigger(availableNow=True)
        .start()
    )
    query.awaitTermination()
    spark.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
