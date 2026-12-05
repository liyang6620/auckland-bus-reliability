"""Stable bronze, silver, and gold contracts shared by all targets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

ObservationSource = Literal["trip_update_time_elapsed", "trip_update_passed_stop"]


@dataclass(frozen=True, slots=True)
class StopUpdate:
    trip_id: str
    route_id: str
    direction_id: int
    stop_id: str
    stop_sequence: int
    arrival_time: int | None
    arrival_delay: int | None
    scheduled_arrival_time: int | None = None
    trip_start_date: str = ""

    def key(self) -> tuple[str, str, int]:
        return (self.trip_id, self.trip_start_date, self.stop_sequence)


@dataclass(frozen=True, slots=True)
class Snapshot:
    feed_timestamp: int
    captured_at: int
    updates: tuple[StopUpdate, ...]


@dataclass(frozen=True, slots=True)
class ObservedArrival:
    trip_id: str
    route_id: str
    direction_id: int
    stop_id: str
    stop_sequence: int
    actual_arrival_time: int
    arrival_delay: int
    scheduled_arrival_time: int | None
    source: ObservationSource
    confidence: Literal["high", "medium"]
    confirmed_at: int
    gtfs_version: str = "unknown"
    trip_start_date: str = ""

    def as_row(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class GoldCoverage:
    route_id: str
    route_short_name: str
    direction_id: int
    direction_label: str
    stop_id: str
    stop_name: str
    platform_code: str
    gtfs_version: str
    time_period: str
    eligible_count: int
    observed_count: int
    low_confidence_count: int
    coverage: float
    median_delay_seconds: float | None
    p90_delay_seconds: float | None
    median_headway_seconds: float | None
    p90_headway_seconds: float | None

    def as_row(self) -> dict[str, Any]:
        return asdict(self)


BRONZE_COLUMNS = (
    "feed_timestamp",
    "captured_at",
    "trip_id",
    "route_id",
    "direction_id",
    "stop_id",
    "stop_sequence",
    "arrival_time",
    "arrival_delay",
    "scheduled_arrival_time",
    "trip_start_date",
)

SILVER_COLUMNS = tuple(ObservedArrival.__dataclass_fields__)
GOLD_COLUMNS = tuple(GoldCoverage.__dataclass_fields__)
