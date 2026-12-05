#!/usr/bin/env python3
"""Audit feed header time against the backed-up capture-hour partition."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from google.transit import gtfs_realtime_pb2


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    args = parser.parse_args()
    offsets: Counter[int] = Counter()
    beyond_limit = 0
    count = 0
    for path in args.raw_root.rglob("*.pb.gz"):
        parts = {part.split("=", 1)[0]: part.split("=", 1)[1]
                 for part in path.parts if "=" in part and part.split("=", 1)[0]
                 in {"year", "month", "day", "hour"}}
        start = int(datetime(
            int(parts["year"]), int(parts["month"]), int(parts["day"]),
            int(parts["hour"]), tzinfo=timezone.utc,
        ).timestamp())
        with gzip.open(path, "rb") as handle:
            message = gtfs_realtime_pb2.FeedMessage.FromString(handle.read())
        feed_time = int(message.header.timestamp)
        count += 1
        if not start <= feed_time < start + 3600:
            offsets[feed_time - start] += 1
            if not start - 120 <= feed_time < start + 3600 + 120:
                beyond_limit += 1
    print(json.dumps({"snapshots": count, "cross_hour": sum(offsets.values()),
                      "beyond_120_seconds": beyond_limit,
                      "offsets": offsets.most_common(12)}))


if __name__ == "__main__":
    main()
