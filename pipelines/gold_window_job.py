"""Compute the latest seven days of gold with bounded driver memory."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

from aklbus.adapters.event_gold import scheduled_candidates
from aklbus.adapters.window_store import WindowStore, window_bounds
from aklbus.core.contracts import ObservedArrival

BRONZE = "workspace.akl_bus_bronze.hourly_events"
REGISTRY = "workspace.akl_bus_bronze.ingested_event_files"
SILVER = "workspace.akl_bus_silver.observed_arrivals"
GOLD = "workspace.akl_bus_gold.route_stop_metrics_events"
CONFIG = Path("/Volumes/workspace/akl_bus_landing/realtime/config")
STATE = Path("/Volumes/workspace/akl_bus_landing/realtime/state/gold_event_state.json.gz")
GOLD_SCHEMA = StructType([
    StructField(name, StringType() if name in {
        "route_id", "route_short_name", "direction_label", "stop_id", "stop_name",
        "platform_code", "gtfs_version", "time_period"
    } else IntegerType() if name in {
        "direction_id", "eligible_count", "observed_count", "low_confidence_count"
    } else DoubleType())
    for name in (
        "route_id", "route_short_name", "direction_id", "direction_label",
        "stop_id", "stop_name", "platform_code", "gtfs_version", "time_period",
        "eligible_count", "observed_count", "low_confidence_count", "coverage",
        "median_delay_seconds", "p90_delay_seconds", "median_headway_seconds",
        "p90_headway_seconds",
    )
])
FLOAT_COLUMNS = {
    "coverage", "median_delay_seconds", "p90_delay_seconds",
    "median_headway_seconds", "p90_headway_seconds",
}


def candidate_rows(bronze, start: int, end: int):  # noqa: ANN001, ANN201
    for row in bronze.select("payload_json").toLocalIterator():
        item = json.loads(row.payload_json)
        if start <= int(item["eligibility_epoch"]) < end:
            yield (
                str(item["trip_id"]), str(item["trip_start_date"]),
                int(item["stop_sequence"]), str(item["route_id"]),
                int(item["direction_id"]), str(item["stop_id"]),
                str(item["time_period"]),
            )


def main(mode: str = "rolling") -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_gold")
    latest = spark.table(REGISTRY).where(F.col("status") == "COMMITTED").agg(
        F.max("source_hour")
    ).first()[0]
    if latest is None:
        print(json.dumps({"groups_updated": 0, "reason": "no_events"}))
        return
    latest = str(latest)
    if STATE.exists():
        with gzip.open(STATE, "rt", encoding="utf-8") as handle:
            prior = json.load(handle)
        if prior.get("version") not in (1, 2):
            raise ValueError("unsupported gold checkpoint version")
        if prior.get("version") == 2 and prior.get("last_hour") == latest \
                and prior.get("mode") == mode:
            print(json.dumps({"groups_updated": 0, "reason": "unchanged_window"}))
            return
    start, end = window_bounds(mode, latest)
    first_hour = datetime.fromtimestamp(start, timezone.utc).strftime("%Y%m%d%H")
    last_hour = datetime.fromtimestamp(end - 1, timezone.utc).strftime("%Y%m%d%H")
    display = json.loads((CONFIG / "display_names.json").read_text(encoding="utf-8"))
    count = 0
    with tempfile.TemporaryDirectory(prefix="aklbus-gold-") as scratch:
        with WindowStore(Path(scratch) / "window.sqlite") as window:
            window.add_candidates(scheduled_candidates(CONFIG, start, end))
            bronze = spark.table(BRONZE).where(
                (F.col("source_hour") >= first_hour)
                & (F.col("source_hour") <= last_hour)
                & (F.col("record_type") == "eligible")
            )
            window.add_candidates(candidate_rows(bronze, start, end))
            silver = spark.table(SILVER).where(
                (F.col("confirmed_at") >= start) & (F.col("confirmed_at") < end)
            )
            window.add_arrivals(
                ObservedArrival(**row.asDict(recursive=True))
                for row in silver.toLocalIterator()
            )
            batch = []
            for row in window.iter_gold(display):
                batch.append({
                    key: float(value) if key in FLOAT_COLUMNS and value is not None else value
                    for key, value in row.items()
                })
                if len(batch) >= 5000:
                    spark.createDataFrame(batch, GOLD_SCHEMA).write.mode(
                        "overwrite" if count == 0 else "append"
                    ).saveAsTable(GOLD)
                    count += len(batch)
                    batch.clear()
            if batch:
                spark.createDataFrame(batch, GOLD_SCHEMA).write.mode(
                    "overwrite" if count == 0 else "append"
                ).saveAsTable(GOLD)
                count += len(batch)
    if not count:
        raise RuntimeError("gold window had no groups")
    temporary = STATE.with_name(f".{STATE.name}.tmp")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump({"version": 2, "last_hour": latest, "mode": mode,
                   "start": start, "end": end}, handle)
    os.replace(temporary, STATE)
    print(json.dumps({"groups_updated": count, "window_start": start,
                      "window_end": end, "mode": mode}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--window-mode", choices=("rolling", "fixed"), default="rolling")
    args = parser.parse_args()
    main(args.window_mode)
