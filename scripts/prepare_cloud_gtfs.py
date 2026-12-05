#!/usr/bin/env python3
"""Create versioned, non-secret cloud lookup files from an AT GTFS archive."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NZ = ZoneInfo("Pacific/Auckland")


def rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    with archive.open(name) as source:
        return list(csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig", newline="")))


def gtfs_date(value: str) -> date:
    return datetime.strptime(value, "%Y%m%d").date()


def gtfs_seconds(value: str) -> int:
    hours, minutes, seconds = (int(part) for part in value.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def reporting_period(epoch_seconds: int) -> str:
    hour = datetime.fromtimestamp(epoch_seconds, NZ).hour
    if 6 <= hour < 9:
        return "AM peak"
    if 9 <= hour < 15:
        return "Interpeak"
    if 15 <= hour < 19:
        return "PM peak"
    return "Evening/overnight"


def active_services(
    service_date: date,
    calendar: list[dict[str, str]],
    exceptions: list[dict[str, str]],
) -> set[str]:
    weekday = service_date.strftime("%A").lower()
    active = {
        row["service_id"]
        for row in calendar
        if gtfs_date(row["start_date"]) <= service_date <= gtfs_date(row["end_date"])
        and row[weekday] == "1"
    }
    for row in exceptions:
        if gtfs_date(row["date"]) != service_date:
            continue
        if row["exception_type"] == "1":
            active.add(row["service_id"])
        elif row["exception_type"] == "2":
            active.discard(row["service_id"])
    return active


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start-date", type=date.fromisoformat, required=True)
    parser.add_argument("--days", type=int, default=8)
    args = parser.parse_args()
    document = args.archive.read_bytes()
    version = f"sha256:{hashlib.sha256(document).hexdigest()}"
    with zipfile.ZipFile(io.BytesIO(document)) as archive:
        routes = rows(archive, "routes.txt")
        stops = rows(archive, "stops.txt")
        trips = rows(archive, "trips.txt")
        stop_times = rows(archive, "stop_times.txt")
        calendar = rows(archive, "calendar.txt")
        exceptions = rows(archive, "calendar_dates.txt")
    route_names = {
        row["route_id"]: (
            row.get("route_short_name") or row.get("route_long_name") or "Unknown route"
        )
        for row in routes
    }
    stop_names = {row["stop_id"]: row.get("stop_name") or "Unknown stop" for row in stops}
    platforms = {row["stop_id"]: row.get("platform_code") or "" for row in stops}
    metadata: dict[str, dict[str, object]] = {}
    trip_rows: dict[str, dict[str, str]] = {}
    headsigns: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    for row in trips:
        direction = int(row.get("direction_id") or 0)
        metadata[row["trip_id"]] = {"route_id": row["route_id"], "direction_id": direction}
        trip_rows[row["trip_id"]] = row
        if row.get("trip_headsign"):
            headsigns[(row["route_id"], direction)][row["trip_headsign"]] += 1
    directions = {
        f"{route_id}|{direction}": counts.most_common(1)[0][0]
        for (route_id, direction), counts in headsigns.items()
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "display_names.json").write_text(
        json.dumps(
            {
                "gtfs_version": version,
                "routes": route_names,
                "stops": stop_names,
                "platforms": platforms,
                "directions": directions,
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    (args.output / "trip_metadata.json").write_text(
        json.dumps(metadata, separators=(",", ":")), encoding="utf-8"
    )
    stop_times_by_trip: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in stop_times:
        stop_times_by_trip[row["trip_id"]].append(row)
    eligible_rows = 0
    for offset in range(args.days):
        service_date = args.start_date + timedelta(days=offset)
        member_name = f"eligible-{service_date:%Y%m%d}.jsonl"
        archive_path = args.output / f"eligible-{service_date:%Y%m%d}.zip"
        with zipfile.ZipFile(
            archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as output_archive:
            document = io.StringIO()
            active = active_services(service_date, calendar, exceptions)
            midnight = datetime.combine(service_date, time.min, tzinfo=NZ)
            for trip_id, trip in trip_rows.items():
                if trip["service_id"] not in active:
                    continue
                direction = int(trip.get("direction_id") or 0)
                for stop in stop_times_by_trip.get(trip_id, []):
                    scheduled = int(
                        (
                            midnight
                            + timedelta(seconds=gtfs_seconds(stop["arrival_time"]))
                        ).timestamp()
                    )
                    document.write(
                        json.dumps(
                            {
                                "trip_id": trip_id,
                                "trip_start_date": service_date.strftime("%Y%m%d"),
                                "stop_sequence": int(stop["stop_sequence"]),
                                "route_id": trip["route_id"],
                                "direction_id": direction,
                                "stop_id": stop["stop_id"],
                                "scheduled_arrival_time": scheduled,
                                "time_period": reporting_period(scheduled),
                            },
                            separators=(",", ":"),
                        )
                        + "\n"
                    )
                    eligible_rows += 1
            output_archive.writestr(member_name, document.getvalue())
    print(
        json.dumps(
            {
                "gtfs_version": version,
                "trips": len(metadata),
                "stops": len(stops),
                "eligible_events": eligible_rows,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
