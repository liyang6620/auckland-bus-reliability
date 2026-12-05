"""Lakeflow expectations that publish the validated silver table."""

from pyspark import pipelines as dp


@dp.table(name="observed_arrivals", comment="Validated observed stop-arrival evidence")
@dp.expect_or_drop(
    "valid_identity", "trip_id IS NOT NULL AND route_id IS NOT NULL AND stop_id IS NOT NULL"
)
@dp.expect_or_drop("valid_direction", "direction_id IN (0, 1)")
@dp.expect_or_drop("valid_sequence", "stop_sequence > 0")
@dp.expect_or_drop("valid_confidence", "confidence IN ('high', 'medium')")
@dp.expect_or_drop(
    "high_confidence_is_elapsed",
    "confidence <> 'high' OR source = 'trip_update_time_elapsed'",
)
def observed_arrivals():
    return spark.readStream.table("workspace.akl_bus_silver.observed_arrivals_stage")  # noqa: F821
