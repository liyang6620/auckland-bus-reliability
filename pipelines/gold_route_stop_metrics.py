"""Create coverage-first route/direction/stop/time-period gold metrics."""

from __future__ import annotations

import json
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession

from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import calculate_gold, time_period

BRONZE = "workspace.akl_bus_bronze.stop_updates"
SILVER = "workspace.akl_bus_silver.observed_arrivals"
GOLD = "workspace.akl_bus_gold.route_stop_metrics"
CONFIG_ROOT = Path("/Volumes/workspace/akl_bus_landing/realtime/config")
NZ = ZoneInfo("Pacific/Auckland")


def main() -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_gold")
    arrivals = [
        ObservedArrival(**row.asDict(recursive=True)) for row in spark.table(SILVER).collect()
    ]

    bronze = spark.table(BRONZE)
    bounds = bronze.agg(
        {"feed_timestamp": "min", "captured_at": "max"}
    ).first().asDict()
    window_start = int(bounds["min(feed_timestamp)"])
    window_end = int(bounds["max(captured_at)"])
    eligible_events: set[tuple[str, str, int, str, int, str, str]] = set()
    first_date = datetime.fromtimestamp(window_start, NZ).date() - timedelta(days=1)
    last_date = datetime.fromtimestamp(window_end, NZ).date()
    for offset in range((last_date - first_date).days + 1):
        service_date = first_date + timedelta(days=offset)
        static_path = CONFIG_ROOT / f"eligible-{service_date:%Y%m%d}.zip"
        if not static_path.exists():
            continue
        member_name = f"eligible-{service_date:%Y%m%d}.jsonl"
        with zipfile.ZipFile(static_path) as archive, archive.open(member_name) as binary_handle:
            for binary_line in binary_handle:
                row = json.loads(binary_line)
                if window_start <= int(row["scheduled_arrival_time"]) <= window_end:
                    eligible_events.add(
                        (
                            row["trip_id"],
                            row["trip_start_date"],
                            int(row["stop_sequence"]),
                            row["route_id"],
                            int(row["direction_id"]),
                            row["stop_id"],
                            row["time_period"],
                        )
                    )
    for row in bronze.select(
        "trip_id", "trip_start_date", "stop_sequence", "route_id", "direction_id",
        "stop_id", "scheduled_arrival_time", "feed_timestamp"
    ).toLocalIterator():
        period_epoch = int(row.scheduled_arrival_time or row.feed_timestamp)
        eligible_events.add(
            (
                row.trip_id,
                row.trip_start_date or "",
                int(row.stop_sequence),
                row.route_id,
                int(row.direction_id),
                row.stop_id,
                time_period(period_epoch),
            )
        )
    eligible = Counter(
        (route_id, direction_id, stop_id, period)
        for _, _, _, route_id, direction_id, stop_id, period in eligible_events
    )
    display = json.loads((CONFIG_ROOT / "display_names.json").read_text(encoding="utf-8"))
    direction_labels = {
        (route_id, int(direction_id)): label
        for key, label in display.get("directions", {}).items()
        for route_id, direction_id in [key.rsplit("|", 1)]
    }
    rows = [
        row.as_row()
        for row in calculate_gold(
            arrivals,
            eligible,
            route_names=display.get("routes", {}),
            stop_names=display.get("stops", {}),
            direction_labels=direction_labels,
            platform_codes=display.get("platforms", {}),
            gtfs_version=display.get("gtfs_version", "unknown"),
        )
    ]
    if rows:
        spark.createDataFrame(rows).write.mode("overwrite").option(
            "overwriteSchema", "true"
        ).saveAsTable(GOLD)


if __name__ == "__main__":
    main()
