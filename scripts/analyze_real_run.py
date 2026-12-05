#!/usr/bin/env python3
"""Audit real snapshots by confirmation source and trace three trips end to end."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from aklbus.core.contracts import ObservedArrival, Snapshot
from aklbus.core.metrics import calculate_gold, percentile
from aklbus.core.observed_arrivals import ObservedArrivalTracker
from aklbus.core.parsing import decode_combined_feed
from scripts.prepare_real_local_config import NZ, scheduled_epoch


def distribution(values: list[int]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "minimum": None, "p10": None, "median": None, "p90": None,
                "maximum": None, "negative_share": None}
    return {
        "count": len(values),
        "minimum": min(values),
        "p10": percentile(values, 0.1),
        "median": float(median(values)),
        "p90": percentile(values, 0.9),
        "maximum": max(values),
        "negative_share": sum(value < 0 for value in values) / len(values),
    }


def load_snapshots(raw: Path, metadata: dict[str, dict[str, object]]) -> list[Snapshot]:
    trip_metadata = {
        trip_id: (str(value["route_id"]), int(value["direction_id"]))
        for trip_id, value in metadata.items()
    }
    return [
        decode_combined_feed(
            gzip.decompress(path.read_bytes()), trip_metadata=trip_metadata
        )
        for path in sorted(raw.rglob("*.pb.gz"))
    ]


def static_times(gtfs: Path) -> dict[tuple[str, int], str]:
    output: dict[tuple[str, int], str] = {}
    with (gtfs / "stop_times.txt").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            output[(row["trip_id"], int(row["stop_sequence"]))] = (
                row.get("arrival_time") or row["departure_time"]
            )
    return output


def schedule_check(
    event: ObservedArrival, static: dict[tuple[str, int], str]
) -> dict[str, object]:
    value = static.get((event.trip_id, event.stop_sequence))
    if value is None or event.scheduled_arrival_time is None:
        return {"gtfs_time": value, "matched": False}
    local_day = datetime.fromtimestamp(event.scheduled_arrival_time, NZ).date()
    candidates = []
    for offset in (-1, 0, 1):
        service_day = local_day.fromordinal(local_day.toordinal() + offset)
        epoch = scheduled_epoch(service_day, value)
        candidates.append((abs(epoch - event.scheduled_arrival_time), service_day, epoch))
    difference, service_day, epoch = min(candidates)
    return {
        "gtfs_time": value,
        "service_date": service_day.isoformat(),
        "gtfs_scheduled_utc": datetime.fromtimestamp(epoch, timezone.utc).isoformat(),
        "realtime_scheduled_utc": datetime.fromtimestamp(
            event.scheduled_arrival_time, timezone.utc
        ).isoformat(),
        "difference_seconds": difference,
        "matched": difference == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--gtfs-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    config = args.data_root / "config"
    metadata = json.loads((config / "trip_metadata.json").read_text(encoding="utf-8"))
    names = json.loads((config / "display_names.json").read_text(encoding="utf-8"))
    eligible_rows = json.loads((config / "eligible.json").read_text(encoding="utf-8"))
    eligible = {
        (row["route_id"], int(row["direction_id"]), row["stop_id"]):
        int(row["eligible_count"])
        for row in eligible_rows
    }
    snapshots = load_snapshots(args.data_root / "raw", metadata)
    tracker = ObservedArrivalTracker()
    confirmed_in_snapshot: dict[tuple[str, int], int] = {}
    last_seen_in_snapshot: dict[tuple[str, int], int] = {}
    for snapshot in snapshots:
        for update in snapshot.updates:
            last_seen_in_snapshot[update.key()] = snapshot.feed_timestamp
        for event in tracker.ingest(snapshot):
            confirmed_in_snapshot[(event.trip_id, event.stop_sequence)] = snapshot.feed_timestamp

    by_source: dict[str, list[int]] = defaultdict(list)
    prediction_lead: list[int] = []
    last_seen_prediction_lead: list[int] = []
    for event in tracker.observed:
        by_source[event.source].append(event.arrival_delay)
        if event.source == "trip_update_passed_stop":
            prediction_lead.append(event.actual_arrival_time - event.confirmed_at)
            last_seen_prediction_lead.append(
                event.actual_arrival_time
                - last_seen_in_snapshot[(event.trip_id, event.stop_sequence)]
            )

    gold = calculate_gold(
        tracker.observed,
        eligible,
        route_names=names["routes"],
        stop_names=names["stops"],
    )
    gold_by_key = {(row.route_id, row.direction_id, row.stop_id): row for row in gold}
    static = static_times(args.gtfs_dir)
    schedule_checks = [schedule_check(event, static) for event in tracker.observed]
    schedule_differences = [
        int(check["difference_seconds"])
        for check in schedule_checks
        if "difference_seconds" in check
    ]

    trip_counts = Counter(event.trip_id for event in tracker.observed)
    mixed = [
        trip_id
        for trip_id, _ in trip_counts.most_common()
        if len({event.source for event in tracker.observed if event.trip_id == trip_id}) > 1
    ]
    selected = list(dict.fromkeys(mixed + [trip for trip, _ in trip_counts.most_common()]))[:3]
    traces = []
    for trip_id in selected:
        trip_events = [event for event in tracker.observed if event.trip_id == trip_id]
        bronze_updates = [
            (snapshot.feed_timestamp, update)
            for snapshot in snapshots
            for update in snapshot.updates
            if update.trip_id == trip_id
        ]
        silver_rows = []
        for event in trip_events[:8]:
            row = event.as_row()
            row["confirmed_feed_timestamp"] = confirmed_in_snapshot[
                (event.trip_id, event.stop_sequence)
            ]
            row["static_schedule_check"] = schedule_check(event, static)
            silver_rows.append(row)
        keys = {(event.route_id, event.direction_id, event.stop_id) for event in trip_events}
        traces.append(
            {
                "trip_id": trip_id,
                "bronze": {
                    "snapshot_count": len({timestamp for timestamp, _ in bronze_updates}),
                    "update_count": len(bronze_updates),
                    "first_feed_timestamp": min(timestamp for timestamp, _ in bronze_updates),
                    "last_feed_timestamp": max(timestamp for timestamp, _ in bronze_updates),
                    "sample": [
                        {"feed_timestamp": timestamp, **asdict(update)}
                        for timestamp, update in bronze_updates[:3]
                    ],
                },
                "silver_total": len(trip_events),
                "silver_by_source": dict(Counter(event.source for event in trip_events)),
                "primary_delay_distribution": distribution(
                    [
                        event.arrival_delay
                        for event in trip_events
                        if event.source == "trip_update_time_elapsed"
                    ]
                ),
                "silver": silver_rows,
                "gold_groups_total": len(keys),
                "gold": [
                    gold_by_key[key].as_row() for key in sorted(keys) if key in gold_by_key
                ][:8],
            }
        )

    passed_future = sum(value > 0 for value in prediction_lead)
    report = {
        "snapshot_count": len(snapshots),
        "window_start_utc": datetime.fromtimestamp(
            min(snapshot.feed_timestamp for snapshot in snapshots), timezone.utc
        ).isoformat(),
        "window_end_utc": datetime.fromtimestamp(
            max(snapshot.feed_timestamp for snapshot in snapshots), timezone.utc
        ).isoformat(),
        "observed_events": len(tracker.observed),
        "delay_distributions_by_confirmation": {
            source: distribution(values) for source, values in sorted(by_source.items())
        },
        "sequence_confirmation_audit": {
            "count": len(prediction_lead),
            "prediction_future_at_last_seen_count": sum(
                value > 0 for value in last_seen_prediction_lead
            ),
            "prediction_future_at_last_seen_share": (
                sum(value > 0 for value in last_seen_prediction_lead)
                / len(last_seen_prediction_lead)
                if last_seen_prediction_lead
                else None
            ),
            "prediction_minus_last_seen_seconds": distribution(
                last_seen_prediction_lead
            ),
            "prediction_still_future_at_confirmation_count": passed_future,
            "prediction_still_future_at_confirmation_share": (
                passed_future / len(prediction_lead) if prediction_lead else None
            ),
            "prediction_minus_confirmation_seconds": distribution(prediction_lead),
            "primary_metric_policy": "time-elapsed/high-confidence only",
        },
        "primary_delay_distribution": distribution(
            by_source.get("trip_update_time_elapsed", [])
        ),
        "static_schedule_checks": {
            "events": len(schedule_checks),
            "found_in_static_gtfs": len(schedule_differences),
            "exact_matches": sum(difference == 0 for difference in schedule_differences),
            "difference_seconds": distribution(schedule_differences),
            "gtfs_times_over_24_count": sum(
                1 for value in static.values() if int(value.split(":", 1)[0]) >= 24
            ),
            "timezone": "Pacific/Auckland",
        },
        "traces": traces,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("snapshot_count", "observed_events")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
