#!/usr/bin/env python3
"""Generate deterministic protobuf snapshots for local Compose acceptance."""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path

from google.transit import gtfs_realtime_pb2


def feed(timestamp: int, rows: list[tuple[str, str, int, str, int, int, int]]) -> bytes:
    message = gtfs_realtime_pb2.FeedMessage()
    message.header.gtfs_realtime_version = "2.0"
    message.header.timestamp = timestamp
    for index, (trip, route, direction, stop, sequence, arrival, delay) in enumerate(rows):
        entity = message.entity.add()
        entity.id = f"fixture-{timestamp}-{index}"
        update = entity.trip_update
        update.trip.trip_id = trip
        update.trip.route_id = route
        update.trip.direction_id = direction
        stop_update = update.stop_time_update.add()
        stop_update.stop_id = stop
        stop_update.stop_sequence = sequence
        stop_update.arrival.time = arrival
        stop_update.arrival.delay = delay
    return message.SerializeToString()


def main() -> int:
    root = Path(os.environ.get("AKLBUS_DATA_ROOT", "D:/akl-bus-reliability"))
    raw = root / "raw" / "fixture"
    raw.mkdir(parents=True, exist_ok=True)
    snapshots = [
        (
            1_020,
            [
                ("trip-a", "70", 0, "stop-1", 1, 1_010, 10),
                ("trip-a", "70", 0, "stop-2", 2, 1_080, 20),
            ],
        ),
        (1_100, [("trip-a", "70", 0, "stop-2", 2, 1_080, 20)]),
        (1_320, [("trip-b", "70", 0, "stop-1", 1, 1_310, 10)]),
    ]
    for timestamp, rows in snapshots:
        (raw / f"{timestamp}.pb.gz").write_bytes(gzip.compress(feed(timestamp, rows), mtime=0))
    config = root / "config"
    config.mkdir(parents=True, exist_ok=True)
    (config / "eligible.json").write_text(
        json.dumps(
            [
                {"route_id": "70", "direction_id": 0, "stop_id": "stop-1", "eligible_count": 2},
                {"route_id": "70", "direction_id": 0, "stop_id": "stop-2", "eligible_count": 1},
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (config / "display_names.json").write_text(
        json.dumps(
            {"routes": {"70": "70"}, "stops": {"stop-1": "Stop One", "stop-2": "Stop Two"}},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"fixture_root={root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
