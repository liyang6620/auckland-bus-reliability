#!/usr/bin/env python3
"""Materialize an exact bounded seven-day gold export from backed-up event files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aklbus.adapters.event_file import parse_event_file
from aklbus.adapters.event_gold import scheduled_candidates
from aklbus.adapters.window_store import WindowStore
from aklbus.core.contracts import GOLD_COLUMNS, ObservedArrival
from pipelines.publish_ready import public_rows, write_atomic, write_manifest

HOUR_FILE = re.compile(r"(\d{10})\.jsonl\.gz$")


def materialize(event_dir: Path, config: Path, output: Path, mode: str) -> dict[str, object]:
    if mode not in ("fixed", "rolling"):
        raise ValueError("unsupported window mode")
    if not (str(output.resolve()).upper().startswith("D:\\") or str(output).startswith("/data/")):
        raise ValueError("event-window output must stay on the D-drive data mount")
    files = sorted(
        (match.group(1), path)
        for path in event_dir.rglob("*.jsonl.gz")
        if (match := HOUR_FILE.fullmatch(path.name))
    )
    if not files:
        raise ValueError("no hourly event files found")
    if mode == "fixed":
        start = int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp())
        end = int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp())
    else:
        latest = datetime.strptime(files[-1][0], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        end = int((latest + timedelta(hours=1)).timestamp())
        start = end - 7 * 86400
    display = json.loads((config / "display_names.json").read_text(encoding="utf-8"))
    started = time.monotonic()
    db = output.parent / "event-window.sqlite"
    db.unlink(missing_ok=True)
    count = 0
    digest = hashlib.sha256()
    with WindowStore(db) as window:
        window.add_candidates(scheduled_candidates(config, start, end))
        for hour, path in files:
            event = parse_event_file(path.read_bytes(), hour)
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

        def output_rows():  # noqa: ANN202
            nonlocal count
            digest.update(b"[")
            for row in window.iter_gold(display):
                if count:
                    digest.update(b",")
                canonical = {
                    column: round(value, 9) if isinstance(value := row.get(column), float)
                    else value
                    for column in GOLD_COLUMNS
                }
                digest.update(json.dumps(
                    canonical, sort_keys=True, separators=(",", ":")
                ).encode())
                count += 1
                yield public_rows([row])[0]
            digest.update(b"]\n")

        write_atomic(output_rows(), output)
        write_manifest(output, output.with_name("metrics.manifest.json"))
    db.unlink(missing_ok=True)
    return {"mode": mode, "source_hours": len(files),
            "gold_groups": count, "gold_sha256": digest.hexdigest(),
            "elapsed_seconds": round(time.monotonic() - started, 3)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("fixed", "rolling"), default="fixed")
    args = parser.parse_args()
    print(json.dumps(materialize(args.event_dir, args.config, args.output, args.mode)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
