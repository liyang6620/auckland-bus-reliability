"""Update only gold groups touched by new bronze hours and confirmed arrivals."""

from __future__ import annotations

import gzip
import json
import os
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import (
    MAX_PLAUSIBLE_DELAY_SECONDS,
    MIN_PLAUSIBLE_DELAY_SECONDS,
    calculate_gold,
    time_period,
)

BRONZE = "workspace.akl_bus_bronze.stop_updates"
SILVER = "workspace.akl_bus_silver.observed_arrivals"
GOLD = "workspace.akl_bus_gold.route_stop_metrics"
CONFIG_ROOT = Path("/Volumes/workspace/akl_bus_landing/realtime/config")
STATE = Path("/Volumes/workspace/akl_bus_landing/realtime/state/gold_state.json.gz")
NZ = ZoneInfo("Pacific/Auckland")


def group_key(route_id: str, direction_id: int, stop_id: str, period: str) -> str:
    return json.dumps([route_id, direction_id, stop_id, period], separators=(",", ":"))


def save_state(state: dict[str, object]) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE.with_name(f".{STATE.name}.tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump(state, handle, separators=(",", ":"))
    os.replace(temporary, STATE)


def initial_state(spark: SparkSession) -> dict[str, object]:
    """One-time migration from materialized gold; no historic bronze-hour replay."""
    bounds = spark.table(BRONZE).agg(
        F.max("feed_timestamp").alias("last_feed_timestamp"),
        F.max("captured_at").alias("window_end"),
    ).first()
    groups: dict[str, dict[str, object]] = {}
    for row in spark.table(GOLD).collect():
        values = row.asDict(recursive=True)
        key = group_key(
            str(values["route_id"]), int(values["direction_id"]),
            str(values["stop_id"]), str(values["time_period"]),
        )
        groups[key] = {
            "eligible_count": int(values["eligible_count"]),
            "low_confidence_count": int(values["low_confidence_count"]),
            "arrivals": [],
        }
    high = spark.table(SILVER).where(
        (F.col("source") == "trip_update_time_elapsed")
        & (F.col("confidence") == "high")
        & F.col("arrival_delay").between(
            MIN_PLAUSIBLE_DELAY_SECONDS, MAX_PLAUSIBLE_DELAY_SECONDS
        )
    )
    for row in high.toLocalIterator():
        values = row.asDict(recursive=True)
        key = group_key(
            str(values["route_id"]), int(values["direction_id"]),
            str(values["stop_id"]),
            time_period(int(values["scheduled_arrival_time"] or values["confirmed_at"])),
        )
        if key in groups:
            groups[key]["arrivals"].append(values)
    return {
        "version": 1,
        "last_feed_timestamp": int(bounds.last_feed_timestamp),
        "window_end": int(bounds.window_end),
        "groups": groups,
    }


def scheduled_events(window_start: int, window_end: int):  # noqa: ANN201
    first_date = datetime.fromtimestamp(window_start, NZ).date() - timedelta(days=1)
    last_date = datetime.fromtimestamp(window_end, NZ).date()
    for offset in range((last_date - first_date).days + 1):
        service_date = first_date + timedelta(days=offset)
        path = CONFIG_ROOT / f"eligible-{service_date:%Y%m%d}.zip"
        if not path.exists():
            continue
        member = f"eligible-{service_date:%Y%m%d}.jsonl"
        with zipfile.ZipFile(path) as archive, archive.open(member) as handle:
            for line in handle:
                row = json.loads(line)
                if window_start < int(row["scheduled_arrival_time"]) <= window_end:
                    yield (
                        str(row["trip_id"]), str(row["trip_start_date"]),
                        int(row["stop_sequence"]), str(row["route_id"]),
                        int(row["direction_id"]), str(row["stop_id"]),
                        str(row["time_period"]),
                    )


def main() -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_gold")
    if not STATE.exists():
        state = initial_state(spark)
        save_state(state)
        print(json.dumps({"gold_state_bootstrapped": True,
                          "groups": len(state["groups"])}))
        return
    with gzip.open(STATE, "rt", encoding="utf-8") as handle:
        state = json.load(handle)
    if state.get("version") != 1:
        raise ValueError("unsupported gold checkpoint version")
    last_feed = int(state["last_feed_timestamp"])
    window_start = int(state["window_end"])
    bronze = spark.table(BRONZE).where(F.col("feed_timestamp") > last_feed)
    bounds = bronze.agg(
        F.max("feed_timestamp").alias("last_feed_timestamp"),
        F.max("captured_at").alias("window_end"),
    ).first()
    if bounds.last_feed_timestamp is None:
        print(json.dumps({"gold_new_hours": 0, "groups_updated": 0}))
        return
    window_end = int(bounds.window_end)
    eligible_events = set(scheduled_events(window_start, window_end))
    eligible_bronze = bronze.where(
        F.coalesce(F.col("scheduled_arrival_time"), F.col("feed_timestamp"))
        .between(window_start + 1, window_end)
    ).select(
        "trip_id", "trip_start_date", "stop_sequence", "route_id", "direction_id",
        "stop_id", "scheduled_arrival_time", "feed_timestamp",
    ).dropDuplicates()
    for row in eligible_bronze.toLocalIterator():
        epoch = int(row.scheduled_arrival_time or row.feed_timestamp)
        eligible_events.add((
            str(row.trip_id), str(row.trip_start_date or ""), int(row.stop_sequence),
            str(row.route_id), int(row.direction_id), str(row.stop_id), time_period(epoch),
        ))
    eligible_delta = Counter(
        group_key(route_id, direction_id, stop_id, period)
        for _, _, _, route_id, direction_id, stop_id, period in eligible_events
    )
    groups = state["groups"]
    touched = set(eligible_delta)
    for key, count in eligible_delta.items():
        group = groups.setdefault(
            key, {"eligible_count": 0, "low_confidence_count": 0, "arrivals": []}
        )
        group["eligible_count"] += count
    silver = spark.table(SILVER).where(F.col("confirmed_at") > last_feed)
    for row in silver.toLocalIterator():
        values = row.asDict(recursive=True)
        key = group_key(
            str(values["route_id"]), int(values["direction_id"]),
            str(values["stop_id"]),
            time_period(int(values["scheduled_arrival_time"] or values["confirmed_at"])),
        )
        group = groups.setdefault(
            key, {"eligible_count": 0, "low_confidence_count": 0, "arrivals": []}
        )
        if (
            values["source"] == "trip_update_time_elapsed"
            and values["confidence"] == "high"
            and MIN_PLAUSIBLE_DELAY_SECONDS <= int(values["arrival_delay"])
            <= MAX_PLAUSIBLE_DELAY_SECONDS
        ):
            group["arrivals"].append(values)
        else:
            group["low_confidence_count"] += 1
        touched.add(key)
    display = json.loads((CONFIG_ROOT / "display_names.json").read_text(encoding="utf-8"))
    directions = {
        (route_id, int(direction_id)): label
        for key, label in display.get("directions", {}).items()
        for route_id, direction_id in [key.rsplit("|", 1)]
    }
    new_rows = []
    for key in sorted(touched):
        route_id, direction_id, stop_id, period = json.loads(key)
        group = groups[key]
        arrivals = [ObservedArrival(**values) for values in group["arrivals"]]
        eligible_count = max(int(group["eligible_count"]), len(arrivals))
        group["eligible_count"] = eligible_count
        result = calculate_gold(
            arrivals, {(route_id, direction_id, stop_id, period): eligible_count},
            route_names=display.get("routes", {}),
            stop_names=display.get("stops", {}),
            direction_labels=directions,
            platform_codes=display.get("platforms", {}),
            gtfs_version=display.get("gtfs_version", "unknown"),
        )[0].as_row()
        result["low_confidence_count"] = int(group["low_confidence_count"])
        new_rows.append(result)
    if new_rows:
        spark.createDataFrame(new_rows).createOrReplaceTempView("akl_bus_gold_updates")
        spark.sql(
            f"""MERGE INTO {GOLD} AS target USING akl_bus_gold_updates AS source
            ON target.route_id = source.route_id
              AND target.direction_id = source.direction_id
              AND target.stop_id = source.stop_id
              AND target.time_period = source.time_period
            WHEN MATCHED THEN UPDATE SET *
            WHEN NOT MATCHED THEN INSERT *"""
        )
    state["last_feed_timestamp"] = int(bounds.last_feed_timestamp)
    state["window_end"] = window_end
    save_state(state)
    print(json.dumps({"previous_feed_timestamp": last_feed,
                      "last_feed_timestamp": int(bounds.last_feed_timestamp),
                      "groups_updated": len(touched),
                      "new_eligible_events": len(eligible_events)}))


if __name__ == "__main__":
    main()
