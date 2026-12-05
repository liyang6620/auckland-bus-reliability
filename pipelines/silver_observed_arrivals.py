"""Incrementally confirm arrivals from new bronze hours with persistent tracker state."""

from __future__ import annotations

import gzip
import json
import os
from dataclasses import fields
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from aklbus.core.contracts import Snapshot, StopUpdate
from aklbus.core.observed_arrivals import ObservedArrivalTracker

SOURCE = "workspace.akl_bus_bronze.stop_updates"
STAGE = "workspace.akl_bus_silver.observed_arrivals_stage"
CONFIG = Path("/Volumes/workspace/akl_bus_landing/realtime/config/display_names.json")
STATE = Path("/Volumes/workspace/akl_bus_landing/realtime/state/silver_tracker.json.gz")
NZ = ZoneInfo("Pacific/Auckland")


def save_state(last_feed_timestamp: int, tracker: ObservedArrivalTracker) -> None:
    service_date = (
        datetime.fromtimestamp(last_feed_timestamp, NZ).date() - timedelta(days=1)
    ).strftime("%Y%m%d")
    tracker.prune_before(service_date, last_feed_timestamp - 36 * 3600)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE.with_name(f".{STATE.name}.tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump(
            {"version": 1, "last_feed_timestamp": last_feed_timestamp,
             "tracker": tracker.dump_state()},
            handle,
            separators=(",", ":"),
        )
    os.replace(temporary, STATE)


def append_new_rows(spark: SparkSession, rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    keys = ["trip_id", "trip_start_date", "stop_sequence"]
    new_rows = spark.createDataFrame(rows).dropDuplicates(keys)
    if not spark.catalog.tableExists(STAGE):
        new_rows.write.mode("overwrite").saveAsTable(STAGE)
        return
    new_rows.createOrReplaceTempView("akl_bus_new_observed")
    spark.sql(
        f"""MERGE INTO {STAGE} AS target
        USING akl_bus_new_observed AS source
        ON target.trip_id = source.trip_id
          AND target.trip_start_date = source.trip_start_date
          AND target.stop_sequence = source.stop_sequence
        WHEN NOT MATCHED THEN INSERT *"""
    )


def main() -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_silver")
    display = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    if STATE.exists():
        with gzip.open(STATE, "rt", encoding="utf-8") as handle:
            state = json.load(handle)
        if state.get("version") != 1:
            raise ValueError("unsupported silver checkpoint version")
        tracker = ObservedArrivalTracker.from_state(state["tracker"])
        last_feed_timestamp = int(state["last_feed_timestamp"])
        bootstrap = False
    else:
        tracker = ObservedArrivalTracker(gtfs_version=display.get("gtfs_version", "unknown"))
        # The existing stage is durable. A one-time overlap reconstructs active trip
        # predictions when migrating from the former full-history implementation.
        stage_max = (
            spark.table(STAGE).agg(F.max("confirmed_at")).first()[0]
            if spark.catalog.tableExists(STAGE) else None
        )
        last_feed_timestamp = max(0, int(stage_max) - 6 * 3600) if stage_max else 0
        bootstrap = stage_max is not None
    columns = {item.name for item in fields(StopUpdate)}
    bronze = spark.table(SOURCE)
    hours = [
        int(row.hour)
        for row in bronze.where(F.col("feed_timestamp") > last_feed_timestamp)
        .selectExpr("floor(feed_timestamp / 3600) AS hour")
        .distinct()
        .orderBy("hour")
        .collect()
    ]
    processed_hours = 0
    inserted_candidates = 0
    for hour in hours:
        current_timestamp: int | None = None
        current_captured_at = 0
        current_updates: list[StopUpdate] = []
        new_rows: list[dict[str, object]] = []

        ordered = bronze.where(
            (bronze.feed_timestamp > last_feed_timestamp)
            & (bronze.feed_timestamp < (hour + 1) * 3600)
        ).orderBy("feed_timestamp", "trip_id", "stop_sequence")
        hour_last_timestamp = last_feed_timestamp
        for source in ordered.toLocalIterator():
            timestamp = int(source.feed_timestamp)
            hour_last_timestamp = max(hour_last_timestamp, timestamp)
            if current_timestamp is not None and timestamp != current_timestamp:
                new_rows.extend(
                    item.as_row()
                    for item in tracker.ingest(
                        Snapshot(current_timestamp, current_captured_at, tuple(current_updates))
                    )
                )
                current_updates.clear()
            current_timestamp = timestamp
            current_captured_at = int(source.captured_at)
            values = source.asDict(recursive=True)
            current_updates.append(StopUpdate(**{name: values.get(name) for name in columns}))
        if current_timestamp is not None:
            new_rows.extend(
                item.as_row()
                for item in tracker.ingest(
                    Snapshot(current_timestamp, current_captured_at, tuple(current_updates))
                )
            )
        append_new_rows(spark, new_rows)
        inserted_candidates += len(new_rows)
        if hour_last_timestamp > last_feed_timestamp:
            last_feed_timestamp = hour_last_timestamp
            save_state(last_feed_timestamp, tracker)
            processed_hours += 1
    print(json.dumps({"processed_hours": processed_hours,
                      "observed_candidates": inserted_candidates,
                      "bootstrap_overlap": bootstrap,
                      "last_feed_timestamp": last_feed_timestamp}, sort_keys=True))


if __name__ == "__main__":
    main()
