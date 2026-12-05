"""Coverage-first delay and headway metrics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime
from statistics import median
from zoneinfo import ZoneInfo

from .contracts import GoldCoverage, ObservedArrival

NZ = ZoneInfo("Pacific/Auckland")
MIN_PLAUSIBLE_DELAY_SECONDS = -1800
MAX_PLAUSIBLE_DELAY_SECONDS = 7200
MAX_PLAUSIBLE_HEADWAY_SECONDS = 4 * 60 * 60


def time_period(epoch_seconds: int) -> str:
    """Return the stable Auckland local reporting period for an observed arrival."""
    hour = datetime.fromtimestamp(epoch_seconds, NZ).hour
    if 6 <= hour < 9:
        return "AM peak"
    if 9 <= hour < 15:
        return "Interpeak"
    if 15 <= hour < 19:
        return "PM peak"
    return "Evening/overnight"


def percentile(values: list[int], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def calculate_gold(
    arrivals: Iterable[ObservedArrival],
    eligible_counts: Mapping[tuple[str, int, str] | tuple[str, int, str, str], int],
    route_names: Mapping[str, str] | None = None,
    stop_names: Mapping[str, str] | None = None,
    direction_labels: Mapping[tuple[str, int], str] | None = None,
    platform_codes: Mapping[str, str] | None = None,
    gtfs_version: str = "unknown",
) -> list[GoldCoverage]:
    """Build primary metrics from high-confidence, time-elapsed events only.

    A stop disappearing after the trip advances proves that the vehicle passed the
    stop, but the last Trip Update value can still be a pre-arrival prediction. Such
    rows remain in silver for coverage diagnostics and are counted separately here;
    they must not influence primary delay or headway values.
    """
    primary: dict[tuple[str, int, str, str], list[ObservedArrival]] = defaultdict(list)
    low_confidence: dict[tuple[str, int, str, str], int] = defaultdict(int)
    for arrival in arrivals:
        key = (
            arrival.route_id,
            arrival.direction_id,
            arrival.stop_id,
            time_period(arrival.scheduled_arrival_time or arrival.confirmed_at),
        )
        plausible_delay = (
            MIN_PLAUSIBLE_DELAY_SECONDS
            <= arrival.arrival_delay
            <= MAX_PLAUSIBLE_DELAY_SECONDS
        )
        if (
            arrival.source == "trip_update_time_elapsed"
            and arrival.confidence == "high"
            and plausible_delay
        ):
            primary[key].append(arrival)
        else:
            low_confidence[key] += 1

    output: list[GoldCoverage] = []
    for eligible_key in sorted(eligible_counts):
        if len(eligible_key) == 4:
            route_id, direction_id, stop_id, period = eligible_key
            rows = sorted(primary.get(eligible_key, []), key=lambda item: item.actual_arrival_time)
            low_count = low_confidence.get(eligible_key, 0)
        else:
            route_id, direction_id, stop_id = eligible_key
            period = "All periods"
            rows = sorted(
                (
                    row
                    for candidate, values in primary.items()
                    if candidate[:3] == eligible_key
                    for row in values
                ),
                key=lambda item: item.actual_arrival_time,
            )
            low_count = sum(
                value
                for candidate, value in low_confidence.items()
                if candidate[:3] == eligible_key
            )
        delays = [row.arrival_delay for row in rows]
        headways = [
            current.actual_arrival_time - previous.actual_arrival_time
            for previous, current in zip(rows, rows[1:], strict=False)
            if current.trip_start_date == previous.trip_start_date
            and 0
            <= current.actual_arrival_time - previous.actual_arrival_time
            <= MAX_PLAUSIBLE_HEADWAY_SECONDS
        ]
        eligible = eligible_counts[eligible_key]
        if eligible < 0:
            raise ValueError(f"eligible_count must be non-negative for {eligible_key}")
        if len(rows) > eligible:
            raise ValueError(f"observed_count exceeds eligible_count for {eligible_key}")
        output.append(
            GoldCoverage(
                route_id=route_id,
                route_short_name=(route_names or {}).get(route_id, "Unknown route"),
                direction_id=direction_id,
                direction_label=(direction_labels or {}).get(
                    (route_id, direction_id), f"Direction {direction_id}"
                ),
                stop_id=stop_id,
                stop_name=(stop_names or {}).get(stop_id, "Unknown stop"),
                platform_code=(platform_codes or {}).get(stop_id, ""),
                gtfs_version=gtfs_version,
                time_period=period,
                eligible_count=eligible,
                observed_count=len(rows),
                low_confidence_count=low_count,
                coverage=len(rows) / eligible if eligible else 0.0,
                median_delay_seconds=float(median(delays)) if delays else None,
                p90_delay_seconds=percentile(delays, 0.9),
                median_headway_seconds=float(median(headways)) if headways else None,
                p90_headway_seconds=percentile(headways, 0.9),
            )
        )
    return output
