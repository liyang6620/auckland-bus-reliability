"""Shared event-window aggregation for local Delta and Databricks jobs."""

from __future__ import annotations

import json
import zipfile
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import calculate_gold, time_period

NZ = ZoneInfo("Pacific/Auckland")


def scheduled_candidates(config_root: Path, start: int, end: int):  # noqa: ANN201
    """Yield eligible static GTFS stops in the half-open UTC window."""
    first_date = datetime.fromtimestamp(start, NZ).date() - timedelta(days=1)
    last_date = datetime.fromtimestamp(end, NZ).date()
    for offset in range((last_date - first_date).days + 1):
        service_date = first_date + timedelta(days=offset)
        path = config_root / f"eligible-{service_date:%Y%m%d}.zip"
        if not path.exists():
            continue
        member = f"eligible-{service_date:%Y%m%d}.jsonl"
        with zipfile.ZipFile(path) as archive, archive.open(member) as handle:
            for line in handle:
                row = json.loads(line)
                if start <= int(row["scheduled_arrival_time"]) < end:
                    yield (
                        str(row["trip_id"]), str(row["trip_start_date"]),
                        int(row["stop_sequence"]), str(row["route_id"]),
                        int(row["direction_id"]), str(row["stop_id"]),
                        str(row["time_period"]),
                    )


def calculate_event_window(
    arrivals: list[ObservedArrival], candidate_rows: Iterable[dict[str, object]],
    config_root: Path, display: dict[str, object], start: int, end: int,
) -> tuple[list[dict[str, object]], int]:
    """Apply one aggregation contract in both deployment targets."""
    eligible_events = set(scheduled_candidates(config_root, start, end))
    for row in candidate_rows:
        if start <= int(row["eligibility_epoch"]) < end:
            eligible_events.add((
                str(row["trip_id"]), str(row["trip_start_date"]),
                int(row["stop_sequence"]), str(row["route_id"]),
                int(row["direction_id"]), str(row["stop_id"]),
                str(row["time_period"]),
            ))
    eligible = Counter(
        (route, direction, stop, period)
        for _, _, _, route, direction, stop, period in eligible_events
    )
    observed_counts = Counter()
    window_arrivals = [item for item in arrivals if start <= item.confirmed_at < end]
    for item in window_arrivals:
        key = (
            item.route_id, item.direction_id, item.stop_id,
            time_period(item.scheduled_arrival_time or item.confirmed_at),
        )
        observed_counts[key] += 1
    for key, count in observed_counts.items():
        eligible[key] = max(eligible[key], count)
    directions = {
        (route, int(direction)): str(label)
        for key, label in display.get("directions", {}).items()
        for route, direction in [key.rsplit("|", 1)]
    }
    rows = [item.as_row() for item in calculate_gold(
        window_arrivals, eligible,
        route_names=display.get("routes", {}), stop_names=display.get("stops", {}),
        direction_labels=directions, platform_codes=display.get("platforms", {}),
        gtfs_version=display.get("gtfs_version", "unknown"),
    )]
    return rows, len(eligible_events)
