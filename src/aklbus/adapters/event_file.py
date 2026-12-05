"""Validate the bounded hourly event-file contract before lake ingestion."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass

from aklbus.core.contracts import ObservedArrival


@dataclass(frozen=True)
class EventFile:
    hour: str
    arrivals: list[dict[str, object]]
    eligible: list[dict[str, object]]
    snapshot_count: int
    update_count: int


def parse_event_file(document: bytes, expected_hour: str) -> EventFile:
    """Reject partial, mismatched, duplicate, or malformed event files."""
    try:
        records = [json.loads(line) for line in gzip.decompress(document).splitlines()]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid compressed hourly event file") from exc
    if len(records) < 2 or records[0] != {
        "record_type": "header", "utc_hour": expected_hour, "version": 1
    }:
        raise ValueError("hourly event header mismatch")
    footer = records[-1]
    if footer.get("record_type") != "footer":
        raise ValueError("hourly event footer missing")
    arrivals: list[dict[str, object]] = []
    eligible: list[dict[str, object]] = []
    seen_arrivals: set[tuple[str, str, int]] = set()
    seen_eligible: set[tuple[object, ...]] = set()
    for row in records[1:-1]:
        kind = row.pop("record_type", None)
        if kind == "arrival":
            item = ObservedArrival(**row)
            key = (item.trip_id, item.trip_start_date, item.stop_sequence)
            if key in seen_arrivals:
                raise ValueError("duplicate arrival identity in event file")
            seen_arrivals.add(key)
            arrivals.append(row)
        elif kind == "eligible":
            if not all(row.get(key) is not None for key in (
                "trip_id", "trip_start_date", "stop_sequence", "route_id",
                "direction_id", "stop_id", "time_period", "eligibility_epoch"
            )):
                raise ValueError("invalid eligibility row")
            eligibility_key = (
                row["trip_id"], row["trip_start_date"], row["stop_sequence"],
                row["route_id"], row["direction_id"], row["stop_id"],
                row["time_period"], row["eligibility_epoch"],
            )
            if eligibility_key in seen_eligible:
                raise ValueError("duplicate eligibility identity in event file")
            seen_eligible.add(eligibility_key)
            eligible.append(row)
        else:
            raise ValueError("unknown event record type")
    if footer.get("observed_count") != len(arrivals) or footer.get(
        "eligible_count"
    ) != len(eligible):
        raise ValueError("hourly event counts do not match footer")
    snapshots = int(footer.get("snapshot_count", -1))
    updates = int(footer.get("update_count", -1))
    if snapshots < 1 or updates < len(arrivals):
        raise ValueError("invalid source counts")
    return EventFile(expected_hour, arrivals, eligible, snapshots, updates)
