#!/usr/bin/env python3
"""Build local eligibility and trip metadata from GTFS for a captured raw window."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aklbus.core.contracts import Snapshot
from aklbus.core.parsing import decode_combined_feed

NZ = ZoneInfo("Pacific/Auckland")


def gtfs_seconds(value: str) -> int:
    hours, minutes, seconds = (int(part) for part in value.split(":"))
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= seconds < 60:
        raise ValueError(f"invalid GTFS time: {value}")
    return hours * 3600 + minutes * 60 + seconds


def scheduled_epoch(service_date: date, value: str) -> int:
    """Convert a GTFS service-day time, including 24:00+, to a UTC epoch."""
    midnight = datetime.combine(service_date, time.min, tzinfo=NZ)
    return int((midnight + timedelta(seconds=gtfs_seconds(value))).timestamp())


def gtfs_date(value: str) -> date:
    return datetime.strptime(value, "%Y%m%d").date()


def active_services(root: Path, service_date: date) -> set[str]:
    active: set[str] = set()
    weekday = service_date.strftime("%A").lower()
    with (root / "calendar.txt").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if (
                gtfs_date(row["start_date"]) <= service_date <= gtfs_date(row["end_date"])
                and row[weekday] == "1"
            ):
                active.add(row["service_id"])
    with (root / "calendar_dates.txt").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if gtfs_date(row["date"]) != service_date:
                continue
            if row["exception_type"] == "1":
                active.add(row["service_id"])
            elif row["exception_type"] == "2":
                active.discard(row["service_id"])
    return active


def captured_window(raw: Path) -> tuple[list[Snapshot], tuple[datetime, datetime]]:
    timestamps = []
    snapshots = []
    for path in sorted(raw.rglob("*.pb.gz")):
        snapshot = decode_combined_feed(gzip.decompress(path.read_bytes()))
        timestamps.append(snapshot.feed_timestamp)
        snapshots.append(snapshot)
    if not timestamps:
        raise RuntimeError("no captured protobuf snapshots found")
    return snapshots, (
        datetime.fromtimestamp(min(timestamps), timezone.utc),
        datetime.fromtimestamp(max(timestamps), timezone.utc),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--gtfs-dir", type=Path, required=True)
    args = parser.parse_args()
    snapshots, (start_utc, end_utc) = captured_window(args.data_root / "raw")
    local_start = start_utc.astimezone(NZ)
    service_dates = (local_start.date() - timedelta(days=1), local_start.date())
    active_by_date = {day: active_services(args.gtfs_dir, day) for day in service_dates}

    trip_instances: list[tuple[str, str, int, str, date]] = []
    trip_definitions: dict[str, tuple[str, int, str]] = {}
    with (args.gtfs_dir / "trips.txt").open(encoding="utf-8-sig", newline="") as handle:
        trip_rows = list(csv.DictReader(handle))

    with (args.gtfs_dir / "routes.txt").open(encoding="utf-8-sig", newline="") as handle:
        route_names = {
            row["route_id"]: (
                row.get("route_short_name")
                or row.get("route_long_name")
                or "Unknown route"
            )
            for row in csv.DictReader(handle)
        }
    with (args.gtfs_dir / "stops.txt").open(encoding="utf-8-sig", newline="") as handle:
        stop_rows = list(csv.DictReader(handle))
        stop_names = {
            row["stop_id"]: (row.get("stop_name") or "Unknown stop") for row in stop_rows
        }
        platform_codes = {
            row["stop_id"]: (row.get("platform_code") or "") for row in stop_rows
        }
    headsign_counts: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    for row in trip_rows:
        headsign = row.get("trip_headsign") or ""
        if headsign:
            headsign_counts[(row["route_id"], int(row.get("direction_id") or 0))][headsign] += 1
    direction_labels = {
        f"{route_id}|{direction_id}": counts.most_common(1)[0][0]
        for (route_id, direction_id), counts in headsign_counts.items()
    }
    for service_date, active in active_by_date.items():
        for row in trip_rows:
            if row["service_id"] in active:
                definition = (
                    row["route_id"], int(row.get("direction_id") or 0), row["service_id"]
                )
                trip_definitions[row["trip_id"]] = definition
                trip_instances.append((row["trip_id"], *definition, service_date))

    stops: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    with (args.gtfs_dir / "stop_times.txt").open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        for row in csv.DictReader(handle):
            if row["trip_id"] not in trip_definitions:
                continue
            seconds = gtfs_seconds(row.get("arrival_time") or row["departure_time"])
            stops[row["trip_id"]].append(
                (row["stop_id"], int(row["stop_sequence"]), seconds)
            )

    static_members: set[tuple[str, int, str, int, str]] = set()
    metadata: dict[str, dict[str, object]] = {}
    for trip_id, route_id, direction_id, _, service_date in trip_instances:
        planned = sorted(stops.get(trip_id, []), key=lambda row: row[1])
        if not planned:
            continue
        midnight = datetime.combine(service_date, time.min, tzinfo=NZ)
        trip_start = (midnight + timedelta(seconds=planned[0][2])).astimezone(timezone.utc)
        trip_end = (midnight + timedelta(seconds=planned[-1][2])).astimezone(timezone.utc)
        if trip_start > end_utc or trip_end < start_utc:
            continue
        existing = metadata.setdefault(
            trip_id, {"route_id": route_id, "direction_id": direction_id}
        )
        if existing != {"route_id": route_id, "direction_id": direction_id}:
            raise RuntimeError(f"ambiguous static metadata for trip {trip_id}")
        for stop_id, sequence, _ in planned:
            static_members.add((trip_id, sequence, route_id, direction_id, stop_id))

    # The realtime feed can contain added or cross-service-day trips that the static
    # window misses. Keep those feed-supplied scheduled stop events in a separately
    # auditable union instead of dropping them or disabling observed <= eligible.
    realtime_members: set[tuple[str, int, str, int, str]] = set()
    for snapshot in snapshots:
        for update in snapshot.updates:  # type: ignore[attr-defined]
            metadata.setdefault(
                update.trip_id,
                {"route_id": update.route_id, "direction_id": update.direction_id},
            )
            realtime_members.add(
                (
                    update.trip_id,
                    update.stop_sequence,
                    update.route_id,
                    update.direction_id,
                    update.stop_id,
                )
            )
    eligible_members = static_members | realtime_members
    eligible: Counter[tuple[str, int, str]] = Counter(
        (route_id, direction_id, stop_id)
        for _, _, route_id, direction_id, stop_id in eligible_members
    )

    config = args.data_root / "config"
    config.mkdir(parents=True, exist_ok=True)
    eligibility_rows = [
        {
            "route_id": route_id,
            "direction_id": direction_id,
            "stop_id": stop_id,
            "eligible_count": count,
        }
        for (route_id, direction_id, stop_id), count in sorted(eligible.items())
    ]
    (config / "eligible.json").write_text(
        json.dumps(eligibility_rows, indent=2), encoding="utf-8"
    )
    (config / "trip_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    (config / "display_names.json").write_text(
        json.dumps(
            {
                "routes": route_names,
                "stops": stop_names,
                "platforms": platform_codes,
                "directions": direction_labels,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    evidence = {
        "window_start": start_utc.isoformat(),
        "window_end": end_utc.isoformat(),
        "static_members": len(static_members),
        "realtime_members": len(realtime_members),
        "union_members": len(eligible_members),
        "realtime_only_members": len(realtime_members - static_members),
        "definition": (
            "static active-trip stops overlapping the capture window union unique "
            "feed-supplied stop events for added or cross-service-day trips"
        ),
    }
    (config / "eligibility_evidence.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "window_start": start_utc.isoformat(),
                "window_end": end_utc.isoformat(),
                "active_trips": len(metadata),
                "eligible_groups": len(eligibility_rows),
                "eligible_events": sum(eligible.values()),
                "realtime_only_events": len(realtime_members - static_members),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
