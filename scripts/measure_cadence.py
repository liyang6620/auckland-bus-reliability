#!/usr/bin/env python3
"""Estimate strict arrival-event loss from reduced AT sampling cadence."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from replay_real_12h import raw_paths

from aklbus.core.observed_arrivals import ObservedArrivalTracker
from aklbus.core.parsing import decode_combined_feed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--start-hour", default="2026112118")
    parser.add_argument("--hours", type=int, default=12)
    parser.add_argument("--every", type=int, default=2)
    args = parser.parse_args()
    start = datetime.strptime(args.start_hour, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    metadata_json = json.loads(args.metadata.read_text(encoding="utf-8"))
    metadata = {trip: (str(value["route_id"]), int(value["direction_id"]))
                for trip, value in metadata_json.items()}
    tracker = ObservedArrivalTracker()
    observations = Counter()
    snapshots = updates = 0
    for offset in range(args.hours):
        hour = (start + timedelta(hours=offset)).strftime("%Y%m%d%H")
        for index, path in enumerate(raw_paths(args.raw_root, hour)):
            if index % args.every:
                continue
            with gzip.open(path, "rb") as handle:
                snapshot = decode_combined_feed(handle.read(), trip_metadata=metadata)
            snapshots += 1
            updates += len(snapshot.updates)
            for item in tracker.ingest(snapshot):
                observations[item.confidence] += 1
    print(json.dumps({"cadence_minutes": args.every, "snapshots": snapshots,
                      "raw_updates": updates,
                      "strict_observed": observations["high"],
                      "lower_confidence": observations["medium"]}))


if __name__ == "__main__":
    main()
