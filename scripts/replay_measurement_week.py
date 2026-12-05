#!/usr/bin/env python3
"""Bounded 12-hour raw/event parity check for the fixed measurement week."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not str(args.output.resolve()).upper().startswith("D:\\"):
        raise ValueError("replay output must stay on D drive")
    window_start = datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc)
    window_end = datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc)
    current = window_start.replace(minute=0)
    prior_state = None
    segments = []
    while current < window_end:
        hours = min(12, int((window_end - current).total_seconds() // 3600) + 1)
        segment_end = current + timedelta(hours=hours)
        path = args.output / current.strftime("%Y%m%d%H")
        summary_path = path / "summary.json"
        state_path = path / "tracker-state.json.gz"
        if summary_path.exists() and state_path.exists():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            if not summary["match"]:
                raise RuntimeError("saved segment hash mismatch")
            segments.append({
                "start_hour": current.strftime("%Y%m%d%H"),
                "hours": hours, "gold_groups": summary["old_groups"],
                "gold_hash": summary["old_hash"],
                "raw_rows": summary["old_raw_rows"],
                "event_rows": summary["new_event_rows"],
            })
            prior_state = state_path
            current = segment_end
            print(json.dumps({"segment": len(segments), "resumed": True}), flush=True)
            continue
        command = [
            sys.executable, str(Path(__file__).with_name("replay_real_12h.py")),
            "--raw-root", str(args.raw_root), "--config", str(args.config),
            "--output", str(path), "--start-hour", current.strftime("%Y%m%d%H"),
            "--hours", str(hours),
            "--single-pass",
            "--window-start", str(int(max(current, window_start).timestamp())),
            "--window-end", str(int(min(segment_end, window_end).timestamp())),
            "--state-output", str(state_path),
        ]
        if prior_state:
            command.extend(["--prior-state", str(prior_state)])
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
        if not summary["match"]:
            raise RuntimeError("measurement-week raw/event gold hash mismatch")
        segments.append({
            "start_hour": current.strftime("%Y%m%d%H"),
            "hours": hours, "gold_groups": summary["old_groups"],
            "gold_hash": summary["old_hash"],
            "raw_rows": summary["old_raw_rows"],
            "event_rows": summary["new_event_rows"],
        })
        print(json.dumps({"segment": len(segments), "start_hour":
                          current.strftime("%Y%m%d%H"), "match": True}), flush=True)
        prior_state = state_path
        current = segment_end
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "week-summary.json").write_text(
        json.dumps({"segments": segments, "all_match": True}, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
