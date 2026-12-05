"""Storage-independent data-quality rules."""

from __future__ import annotations

from .contracts import StopUpdate


def metric_candidate_rejection(update: StopUpdate) -> str | None:
    if not update.trip_id:
        return "missing_trip_id"
    if not update.route_id:
        return "missing_route_id"
    if update.direction_id not in (0, 1):
        return "missing_or_invalid_direction_id"
    if not update.stop_id:
        return "missing_stop_id"
    if update.stop_sequence <= 0:
        return "invalid_stop_sequence"
    if update.arrival_time is None or update.arrival_delay is None:
        return "missing_arrival_time_or_delay"
    return None
