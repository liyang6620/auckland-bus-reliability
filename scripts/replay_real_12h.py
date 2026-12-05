#!/usr/bin/env python3
"""Compare old raw and new event paths on the same twelve backed-up hours."""

from __future__ import annotations

import argparse
import gc
import gzip
import hashlib
import json
import time
import zipfile
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aklbus.adapters.hourly_events import build_hour, state_after_hour, tracker_from_state
from aklbus.core.contracts import ObservedArrival, Snapshot
from aklbus.core.metrics import calculate_gold, time_period
from aklbus.core.normalization import normalized_gold_sha256
from aklbus.core.parsing import decode_combined_feed
from aklbus.core.quality import metric_candidate_rejection


def raw_paths(root: Path, hour: str) -> list[Path]:
    directory = (root / "raw" / f"year={hour[:4]}" / f"month={hour[4:6]}" /
                 f"day={hour[6:8]}" / f"hour={hour[8:10]}")
    return sorted(directory.glob("*.pb.gz"))


def payloads(paths: list[Path]):  # noqa: ANN202
    for path in paths:
        with gzip.open(path, "rb") as handle:
            yield handle.read(), None


def static_candidates(config: Path, start: int, end: int) -> set[tuple]:
    members: set[tuple] = set()
    first_day = datetime.fromtimestamp(start, timezone.utc).date() - timedelta(days=1)
    last_day = datetime.fromtimestamp(end, timezone.utc).date() + timedelta(days=1)
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        archive_path = config / f"eligible-{day:%Y%m%d}.zip"
        if not archive_path.exists():
            continue
        with zipfile.ZipFile(archive_path) as archive:
            with archive.open(f"eligible-{day:%Y%m%d}.jsonl") as member:
                for line in member:
                    row = json.loads(line)
                    scheduled = int(row["scheduled_arrival_time"])
                    if start <= scheduled < end:
                        members.add((
                            str(row["trip_id"]), str(row["trip_start_date"]),
                            int(row["stop_sequence"]), str(row["route_id"]),
                            int(row["direction_id"]), str(row["stop_id"]),
                            str(row["time_period"]),
                        ))
    return members


def old_path(hours: list[str], root: Path, metadata: dict[str, tuple[str, int]],
             gtfs_version: str, start: int, end: int, prior_state: bytes | None,
             ) -> tuple[tuple[ObservedArrival, ...], set[tuple], int]:
    tracker = tracker_from_state(prior_state, gtfs_version)
    eligible: set[tuple] = set()
    total_updates = 0
    for hour in hours:
        for payload, _ in payloads(raw_paths(root, hour)):
            snapshot = decode_combined_feed(payload, trip_metadata=metadata)
            tracker.ingest(snapshot)
            total_updates += len(snapshot.updates)
            for update in snapshot.updates:
                if metric_candidate_rejection(update) is not None:
                    continue
                epoch = update.scheduled_arrival_time or snapshot.feed_timestamp
                if not start <= epoch < end:
                    continue
                eligible.add((
                    update.trip_id, update.trip_start_date, update.stop_sequence,
                    update.route_id, update.direction_id, update.stop_id,
                    time_period(update.scheduled_arrival_time or snapshot.feed_timestamp),
                ))
    observed = tuple(item for item in tracker.observed if start <= item.confirmed_at < end)
    return observed, eligible, total_updates


def new_path(hours: list[str], root: Path, output: Path,
             metadata: dict[str, tuple[str, int]], gtfs_version: str,
             start: int, end: int, prior_state: bytes | None,
             on_snapshot: Callable[[Snapshot], None] | None = None,
             ) -> tuple[list[ObservedArrival], set[tuple], list[dict[str, object]], bytes]:
    tracker = tracker_from_state(prior_state, gtfs_version)
    arrivals: dict[tuple[str, str, int], ObservedArrival] = {}
    eligible: set[tuple] = set()
    profiles = []
    for hour in hours:
        paths = raw_paths(root, hour)
        destination = output / f"{hour}.jsonl.gz"
        started = time.monotonic()
        result = build_hour(hour, payloads(paths), tracker=tracker,
                            trip_metadata=metadata, destination=destination,
                            on_snapshot=on_snapshot)
        state = state_after_hour(tracker, hour)
        tracker = tracker_from_state(state, gtfs_version)
        with gzip.open(destination, "rt", encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                if row["record_type"] == "arrival":
                    row.pop("record_type")
                    item = ObservedArrival(**row)
                    if start <= item.confirmed_at < end:
                        arrivals[(item.trip_id, item.trip_start_date, item.stop_sequence)] = item
                elif row["record_type"] == "eligible":
                    if not start <= int(row["eligibility_epoch"]) < end:
                        continue
                    eligible.add((
                        row["trip_id"], row["trip_start_date"], row["stop_sequence"],
                        row["route_id"], row["direction_id"], row["stop_id"],
                        row["time_period"],
                    ))
        profiles.append({
            "hour": hour, "snapshots": result.snapshot_count,
            "raw_rows": result.update_count,
            "event_rows": result.observed_count + result.eligible_count,
            "observed_rows": result.observed_count,
            "raw_compressed_bytes": sum(path.stat().st_size for path in paths),
            "event_compressed_bytes": result.event_bytes,
            "tracker_state_bytes": len(state),
            "elapsed_seconds": round(time.monotonic() - started, 3),
        })
    return list(arrivals.values()), eligible, profiles, state


def gold_hash(arrivals: tuple[ObservedArrival, ...] | list[ObservedArrival],
              candidates: set[tuple], static: set[tuple], display: dict) -> tuple[str, int]:
    eligible = Counter((route, direction, stop, period)
                       for _, _, _, route, direction, stop, period in static | candidates)
    observed = Counter((item.route_id, item.direction_id, item.stop_id,
                        time_period(item.scheduled_arrival_time or item.confirmed_at))
                       for item in arrivals)
    for key, count in observed.items():
        eligible[key] = max(eligible[key], count)
    directions = {(route, int(direction)): label
                  for key, label in display.get("directions", {}).items()
                  for route, direction in [key.rsplit("|", 1)]}
    rows = calculate_gold(
        arrivals, eligible, route_names=display.get("routes", {}),
        stop_names=display.get("stops", {}), direction_labels=directions,
        platform_codes=display.get("platforms", {}),
        gtfs_version=display["gtfs_version"],
    )
    return normalized_gold_sha256(row.as_row() for row in rows), len(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start-hour", default="2026112118")
    parser.add_argument("--hours", type=int, default=12)
    parser.add_argument("--prior-state", type=Path)
    parser.add_argument("--state-output", type=Path)
    parser.add_argument("--window-start", type=int)
    parser.add_argument("--window-end", type=int)
    parser.add_argument("--single-pass", action="store_true")
    args = parser.parse_args()
    start = datetime.strptime(args.start_hour, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    hours = [(start + timedelta(hours=i)).strftime("%Y%m%d%H") for i in range(args.hours)]
    if any(not raw_paths(args.raw_root, hour) for hour in hours):
        raise RuntimeError("a selected source hour has no backed-up snapshots")
    raw_metadata = json.loads((args.config / "trip_metadata.json").read_text(encoding="utf-8"))
    metadata = {key: (str(value["route_id"]), int(value["direction_id"]))
                for key, value in raw_metadata.items()}
    display = json.loads((args.config / "display_names.json").read_text(encoding="utf-8"))
    end = start + timedelta(hours=args.hours)
    window_start = args.window_start or int(start.timestamp())
    window_end = args.window_end or int(end.timestamp())
    prior_state = args.prior_state.read_bytes() if args.prior_state else None
    static = static_candidates(args.config, window_start, window_end)

    args.output.mkdir(parents=True, exist_ok=True)
    if args.single_pass:
        old_tracker = tracker_from_state(prior_state, display["gtfs_version"])
        old_arrivals: list[ObservedArrival] = []
        old_candidates: set[tuple] = set()
        old_rows = 0

        def observe_old(snapshot: Snapshot) -> None:
            nonlocal old_rows
            old_rows += len(snapshot.updates)
            old_arrivals.extend(
                item for item in old_tracker.ingest(snapshot)
                if window_start <= item.confirmed_at < window_end
            )
            for update in snapshot.updates:
                if metric_candidate_rejection(update) is not None:
                    continue
                epoch = update.scheduled_arrival_time or snapshot.feed_timestamp
                if window_start <= epoch < window_end:
                    old_candidates.add((
                        update.trip_id, update.trip_start_date, update.stop_sequence,
                        update.route_id, update.direction_id, update.stop_id,
                        time_period(update.scheduled_arrival_time or snapshot.feed_timestamp),
                    ))

        new_arrivals, new_candidates, profiles, final_state = new_path(
            hours, args.raw_root, args.output, metadata, display["gtfs_version"],
            window_start, window_end, prior_state, on_snapshot=observe_old,
        )
        old_seconds = None
        old_hash, old_groups = gold_hash(old_arrivals, old_candidates, static, display)
    else:
        old_started = time.monotonic()
        old_arrivals, old_candidates, old_rows = old_path(
            hours, args.raw_root, metadata, display["gtfs_version"],
            window_start, window_end, prior_state,
        )
        old_hash, old_groups = gold_hash(old_arrivals, old_candidates, static, display)
        old_seconds = round(time.monotonic() - old_started, 3)
        del old_arrivals, old_candidates
        gc.collect()
        new_arrivals, new_candidates, profiles, final_state = new_path(
            hours, args.raw_root, args.output, metadata, display["gtfs_version"],
            window_start, window_end, prior_state,
        )
    new_hash, new_groups = gold_hash(new_arrivals, new_candidates, static, display)
    result = {
        "old_hash": old_hash, "new_hash": new_hash, "match": old_hash == new_hash,
        "old_groups": old_groups, "new_groups": new_groups,
        "old_raw_rows": old_rows,
        "new_event_rows": sum(int(item["event_rows"]) for item in profiles),
        "raw_compressed_bytes": sum(int(item["raw_compressed_bytes"]) for item in profiles),
        "event_compressed_bytes": sum(int(item["event_compressed_bytes"]) for item in profiles),
        "old_seconds": old_seconds, "profiles": profiles,
    }
    (args.output / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if args.state_output:
        args.state_output.parent.mkdir(parents=True, exist_ok=True)
        args.state_output.write_bytes(final_state)
    print(json.dumps({key: value for key, value in result.items() if key != "profiles"}))
    profile_digest = hashlib.sha256(json.dumps(profiles, sort_keys=True).encode()).hexdigest()
    print("profiles_sha256=" + profile_digest)
    return 0 if result["match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
