"""Merge compact observed arrivals into silver without running a tracker in Spark."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType, LongType, StringType, StructField, StructType

BRONZE = "workspace.akl_bus_bronze.hourly_events"
STAGE = "workspace.akl_bus_silver.observed_arrivals_stage"
STATE = Path("/Volumes/workspace/akl_bus_landing/realtime/state/silver_event_cursor.json")

ARRIVAL_SCHEMA = StructType([
    StructField("trip_id", StringType()),
    StructField("route_id", StringType()),
    StructField("direction_id", IntegerType()),
    StructField("stop_id", StringType()),
    StructField("stop_sequence", IntegerType()),
    StructField("actual_arrival_time", LongType()),
    StructField("arrival_delay", IntegerType()),
    StructField("scheduled_arrival_time", LongType()),
    StructField("source", StringType()),
    StructField("confidence", StringType()),
    StructField("confirmed_at", LongType()),
    StructField("gtfs_version", StringType()),
    StructField("trip_start_date", StringType()),
])


def main() -> None:
    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    spark.sql("CREATE SCHEMA IF NOT EXISTS workspace.akl_bus_silver")
    last_hour = json.loads(STATE.read_text(encoding="utf-8"))["last_hour"] if STATE.exists() else ""
    new = spark.table(BRONZE).where(F.col("source_hour") > last_hour)
    maximum = new.agg(F.max("source_hour")).first()[0]
    if maximum is None:
        print(json.dumps({"silver_new_event_hours": 0, "last_hour": last_hour}))
        return
    rows = (
        new.where(F.col("record_type") == "arrival")
        .select(F.from_json("payload_json", ARRIVAL_SCHEMA).alias("item"))
        .select("item.*")
        .dropDuplicates(["trip_id", "trip_start_date", "stop_sequence"])
    )
    if spark.catalog.tableExists(STAGE):
        rows.createOrReplaceTempView("aklbus_new_silver_events")
        spark.sql(
            f"""MERGE INTO {STAGE} AS target USING aklbus_new_silver_events AS source
            ON target.trip_id = source.trip_id
              AND target.trip_start_date = source.trip_start_date
              AND target.stop_sequence = source.stop_sequence
            WHEN NOT MATCHED THEN INSERT *"""
        )
    else:
        rows.write.mode("overwrite").saveAsTable(STAGE)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE.with_name(f".{STATE.name}.tmp")
    temporary.write_text(json.dumps({"version": 1, "last_hour": maximum}), encoding="utf-8")
    os.replace(temporary, STATE)
    print(json.dumps({"silver_last_hour": maximum, "tracker_executed": False}))


if __name__ == "__main__":
    main()
