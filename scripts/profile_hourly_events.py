#!/usr/bin/env python3
"""Profile one backed-up raw hour without contacting AWS or Databricks."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

from aklbus.adapters.hourly_events import build_hour, state_after_hour, tracker_from_state


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--display", type=Path)
    parser.add_argument("--prior-state", type=Path)
    parser.add_argument("--state-output", type=Path)
    parser.add_argument("--hour", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    hour = args.hour
    raw_hour = (args.raw_root / "raw" / f"year={hour[:4]}" /
                f"month={hour[4:6]}" / f"day={hour[6:8]}" / f"hour={hour[8:10]}")
    paths = sorted(raw_hour.glob("*.pb.gz"))
    raw_bytes = sum(path.stat().st_size for path in paths)
    metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
    trip_metadata = {key: (str(value["route_id"]), int(value["direction_id"]))
                     for key, value in metadata.items()}
    gtfs_version = (
        str(json.loads(args.display.read_text(encoding="utf-8"))["gtfs_version"])
        if args.display else "unknown"
    )
    prior = args.prior_state.read_bytes() if args.prior_state else None
    tracker = tracker_from_state(prior, gtfs_version)

    def snapshots():  # noqa: ANN202
        for path in paths:
            with gzip.open(path, "rb") as handle:
                yield handle.read(), None

    started = time.monotonic()
    result = build_hour(hour, snapshots(), tracker=tracker,
                        trip_metadata=trip_metadata, destination=args.output)
    state_bytes = state_after_hour(tracker, hour)
    if args.state_output:
        args.state_output.parent.mkdir(parents=True, exist_ok=True)
        args.state_output.write_bytes(state_bytes)
    print(json.dumps({"hour": hour, "snapshot_count": result.snapshot_count,
                      "update_count": result.update_count,
                      "observed_count": result.observed_count,
                      "eligible_count": result.eligible_count,
                      "raw_bytes": raw_bytes, "event_bytes": result.event_bytes,
                      "state_bytes": len(state_bytes),
                      "elapsed_seconds": round(time.monotonic() - started, 3)}))


if __name__ == "__main__":
    main()
