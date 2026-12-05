"""Emit one sanitized cloud-acceptance summary without using a SQL warehouse."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

BRONZE = "workspace.akl_bus_bronze.stop_updates"
SILVER = "workspace.akl_bus_silver.observed_arrivals"
GOLD = "workspace.akl_bus_gold.route_stop_metrics"
DESTINATION = Path("/Volumes/workspace/akl_bus_landing/realtime/exports/acceptance.json")
LANDING = Path("/Volumes/workspace/akl_bus_landing/realtime/raw")
NZ = ZoneInfo("Pacific/Auckland")


def time_period(epoch_seconds: int) -> str:
    hour = datetime.fromtimestamp(epoch_seconds, NZ).hour
    if 6 <= hour < 9:
        return "AM peak"
    if 9 <= hour < 15:
        return "Interpeak"
    if 15 <= hour < 19:
        return "PM peak"
    return "Evening/overnight"


def scalar(row: object, name: str) -> int | float | None:
    value = row[name]  # type: ignore[index]
    return value.item() if hasattr(value, "item") else value


def main() -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    bronze_count = spark.table(BRONZE).count()
    silver = spark.table(SILVER)
    silver_stats = silver.agg(
        F.count("*").alias("rows"),
        F.sum(
            F.when(
                (F.col("confidence") == "high")
                & (F.col("source") == "trip_update_time_elapsed"),
                1,
            ).otherwise(0)
        ).alias("strict_rows"),
    ).first()
    gold = spark.table(GOLD)
    gold_stats = gold.agg(
        F.count("*").alias("rows"),
        F.sum(
            F.when((F.col("coverage") < 0.5) | (F.col("observed_count") < 2), 1).otherwise(0)
        ).alias("insufficient_groups"),
        F.min("coverage").alias("coverage_min"),
        F.avg("coverage").alias("coverage_mean"),
        F.max("coverage").alias("coverage_max"),
        F.min("median_delay_seconds").alias("median_delay_min"),
        F.avg("median_delay_seconds").alias("median_delay_mean"),
        F.max("median_delay_seconds").alias("median_delay_max"),
        F.min("median_headway_seconds").alias("median_headway_min"),
        F.avg("median_headway_seconds").alias("median_headway_mean"),
        F.max("median_headway_seconds").alias("median_headway_max"),
        F.percentile_approx("median_delay_seconds", 0.5).alias("median_delay_group_p50"),
        F.percentile_approx("median_headway_seconds", 0.5).alias("median_headway_group_p50"),
    ).first()
    duplicate_keys = (
        spark.table(BRONZE)
        .groupBy(
            "adapter_source_path",
            "adapter_member_name",
            "feed_timestamp",
            "trip_id",
            "trip_start_date",
            "stop_sequence",
        )
        .count()
        .where(F.col("count") > 1)
    )
    duplicate_stats = duplicate_keys.agg(
        F.count("*").alias("duplicate_keys"),
        F.sum(F.col("count") - 1).alias("excess_rows"),
        F.countDistinct("adapter_source_path").alias("affected_archives"),
    ).first()
    source_archives = spark.table(BRONZE).select("adapter_source_path").distinct().count()

    # Reconstruct the old aggregation from the already materialized silver table;
    # this does not rerun the old gold job or the SQL warehouse.
    old_groups: dict[tuple[str, int, str, str], list[dict[str, object]]] = defaultdict(list)
    for row in silver.collect():
        item = row.asDict(recursive=True)
        if item["source"] == "trip_update_time_elapsed" and item["confidence"] == "high":
            key = (
                str(item["route_id"]),
                int(item["direction_id"]),
                str(item["stop_id"]),
                time_period(int(item["scheduled_arrival_time"] or item["confirmed_at"])),
            )
            old_groups[key].append(item)
    old_delay_medians = [
        median([int(item["arrival_delay"]) for item in group]) for group in old_groups.values()
    ]
    old_headway_medians = []
    for group in old_groups.values():
        ordered = sorted(group, key=lambda item: int(item["actual_arrival_time"]))
        gaps = [
            int(current["actual_arrival_time"]) - int(previous["actual_arrival_time"])
            for previous, current in zip(ordered, ordered[1:], strict=False)
        ]
        if gaps:
            old_headway_medians.append(median(gaps))
    silver_rows = int(scalar(silver_stats, "rows") or 0)
    strict_rows = int(scalar(silver_stats, "strict_rows") or 0)
    landing_files = list(LANDING.glob("*.zip")) if LANDING.exists() else []
    report = {
        "bronze_rows": bronze_count,
        "silver_rows": silver_rows,
        "strict_observed_rows": strict_rows,
        "strict_observed_share": strict_rows / silver_rows if silver_rows else 0.0,
        "gold_rows": int(scalar(gold_stats, "rows") or 0),
        "insufficient_groups": int(scalar(gold_stats, "insufficient_groups") or 0),
        "coverage_min": scalar(gold_stats, "coverage_min"),
        "coverage_mean": scalar(gold_stats, "coverage_mean"),
        "coverage_max": scalar(gold_stats, "coverage_max"),
        "median_delay_min": scalar(gold_stats, "median_delay_min"),
        "median_delay_mean": scalar(gold_stats, "median_delay_mean"),
        "median_delay_max": scalar(gold_stats, "median_delay_max"),
        "median_headway_min": scalar(gold_stats, "median_headway_min"),
        "median_headway_mean": scalar(gold_stats, "median_headway_mean"),
        "median_headway_max": scalar(gold_stats, "median_headway_max"),
        "median_delay_group_p50": scalar(gold_stats, "median_delay_group_p50"),
        "median_headway_group_p50": scalar(gold_stats, "median_headway_group_p50"),
        "old_median_delay_group_p50": median(old_delay_medians) if old_delay_medians else None,
        "old_median_headway_group_p50": (
            median(old_headway_medians) if old_headway_medians else None
        ),
        "source_archives": source_archives,
        "bronze_duplicate_keys": int(scalar(duplicate_stats, "duplicate_keys") or 0),
        "bronze_excess_rows": int(scalar(duplicate_stats, "excess_rows") or 0),
        "bronze_affected_archives": int(scalar(duplicate_stats, "affected_archives") or 0),
        "landing_files": len(landing_files),
        "landing_bytes": sum(path.stat().st_size for path in landing_files),
    }
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    temporary = DESTINATION.with_name(f".{DESTINATION.name}.tmp")
    temporary.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
    os.replace(temporary, DESTINATION)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
