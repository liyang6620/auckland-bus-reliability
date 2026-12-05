#!/usr/bin/env python3
"""Check the shared local/cloud gold adapter against a saved real-data replay."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aklbus.adapters.event_file import parse_event_file
from aklbus.adapters.event_gold import calculate_event_window, scheduled_candidates
from aklbus.adapters.window_store import WindowStore
from aklbus.core.contracts import ObservedArrival
from aklbus.core.normalization import normalized_gold_sha256


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--bounded", action="store_true")
    args = parser.parse_args()
    summary = json.loads((args.event_dir / "summary.json").read_text(encoding="utf-8"))
    hours = [str(item["hour"]) for item in summary["profiles"]]
    start = int(datetime.strptime(min(hours), "%Y%m%d%H").replace(
        tzinfo=timezone.utc).timestamp())
    end = int((datetime.strptime(max(hours), "%Y%m%d%H").replace(
        tzinfo=timezone.utc) + timedelta(hours=1)).timestamp())
    display = json.loads((args.config / "display_names.json").read_text(encoding="utf-8"))
    if args.bounded:
        db = args.event_dir / "bounded-gold.sqlite"
        db.unlink(missing_ok=True)
        with WindowStore(db) as window:
            window.add_candidates(scheduled_candidates(args.config, start, end))
            for hour in hours:
                event = parse_event_file(
                    (args.event_dir / f"{hour}.jsonl.gz").read_bytes(), hour
                )
                window.add_candidates(
                    (str(row["trip_id"]), str(row["trip_start_date"]),
                     int(row["stop_sequence"]), str(row["route_id"]),
                     int(row["direction_id"]), str(row["stop_id"]),
                     str(row["time_period"]))
                    for row in event.eligible
                    if start <= int(row["eligibility_epoch"]) < end
                )
                window.add_arrivals(
                    ObservedArrival(**row) for row in event.arrivals
                    if start <= int(row["confirmed_at"]) < end
                )
            rows = list(window.iter_gold(display))
        db.unlink(missing_ok=True)
    else:
        arrivals = []
        candidates = []
        for hour in hours:
            event = parse_event_file(
                (args.event_dir / f"{hour}.jsonl.gz").read_bytes(), hour
            )
            arrivals.extend(ObservedArrival(**row) for row in event.arrivals)
            candidates.extend(event.eligible)
        rows, _ = calculate_event_window(arrivals, candidates, args.config, display, start, end)
    actual = normalized_gold_sha256(rows)
    expected = summary["new_hash"]
    print(json.dumps({"shared_gold_hash": actual, "replay_gold_hash": expected,
                      "match": actual == expected, "gold_groups": len(rows)}))
    return 0 if actual == expected else 1


if __name__ == "__main__":
    raise SystemExit(main())
