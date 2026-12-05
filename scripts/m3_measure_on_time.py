#!/usr/bin/env python3
"""Measure M3 on-time rates from the verified fixed-window event files."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from aklbus.core.metrics import time_period

START = int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp())
HOUR_FILE = re.compile(r"^\d{10}\.jsonl\.gz$")
PERIODS = ("AM peak", "Interpeak", "PM peak", "Evening/overnight")
EARLY = -60
LATE = 300


def measure(event_dir: Path, database: Path) -> dict[str, object]:
    if not str(database.resolve()).upper().startswith("D:\\"):
        raise ValueError("temporary database must be on D")
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    files = sorted(path for path in event_dir.rglob("*.jsonl.gz")
                   if HOUR_FILE.fullmatch(path.name))
    if len(files) != 169:
        raise ValueError("expected exactly 169 verified hour files")
    db = sqlite3.connect(database)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute("""CREATE TABLE arrivals(
            trip TEXT NOT NULL, service_day TEXT NOT NULL, stop_sequence INTEGER NOT NULL,
            route TEXT NOT NULL, period TEXT NOT NULL, delay INTEGER NOT NULL,
            source TEXT NOT NULL, confidence TEXT NOT NULL,
            PRIMARY KEY(trip,service_day,stop_sequence)
        ) WITHOUT ROWID""")
        for path in files:
            batch = []
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    row = json.loads(line)
                    if row.get("record_type") != "arrival":
                        continue
                    confirmed = int(row["confirmed_at"])
                    if not START <= confirmed < END:
                        continue
                    period = time_period(int(row.get("scheduled_arrival_time") or confirmed))
                    batch.append((row["trip_id"], row["trip_start_date"],
                                  int(row["stop_sequence"]), row["route_id"], period,
                                  int(row["arrival_delay"]), row["source"],
                                  row["confidence"]))
                    if len(batch) == 4096:
                        db.executemany("INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?)",
                                       batch)
                        batch.clear()
            if batch:
                db.executemany("INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?)", batch)
            db.commit()
        total = int(db.execute("SELECT count(*) FROM arrivals").fetchone()[0])
        strict_where = ("source='trip_update_time_elapsed' AND confidence='high' "
                        "AND delay BETWEEN -1800 AND 7200")
        strict_total = int(db.execute(
            f"SELECT count(*) FROM arrivals WHERE {strict_where}"
        ).fetchone()[0])
        if total != 2_824_168 or strict_total != 1_125_142:
            raise ValueError("strict event totals differ from final report")
        counts: dict[str, dict[str, int]] = defaultdict(lambda: {"observed": 0, "on_time": 0})
        histogram: Counter[str] = Counter()
        delay_frequency: Counter[int] = Counter()
        for period, delay, count in db.execute(
            f"SELECT period, delay, count(*) FROM arrivals WHERE {strict_where} "
            "GROUP BY period, delay ORDER BY period, delay"
        ):
            n = int(count)
            delay = int(delay)
            counts[str(period)]["observed"] += n
            delay_frequency[delay] += n
            if EARLY <= delay <= LATE:
                counts[str(period)]["on_time"] += n
                histogram["on_time_-1_to_+5_minutes"] += n
            elif delay < -300:
                histogram["early_more_than_5_minutes"] += n
            elif delay < EARLY:
                histogram["early_5_to_1_minutes"] += n
            elif delay <= 900:
                histogram["late_5_to_15_minutes"] += n
            elif delay <= 1800:
                histogram["late_15_to_30_minutes"] += n
            else:
                histogram["late_more_than_30_minutes"] += n

        def quantile(probability: float) -> float:
            target = (strict_total - 1) * probability
            lower_index = int(target)
            upper_index = min(lower_index + 1, strict_total - 1)
            seen = 0
            values: list[int] = []
            for delay in sorted(delay_frequency):
                next_seen = seen + delay_frequency[delay]
                for index in (lower_index, upper_index):
                    if seen <= index < next_seen:
                        values.append(delay)
                if next_seen > upper_index:
                    break
                seen = next_seen
            if len(values) != 2:
                raise RuntimeError("delay quantile lookup failed")
            return values[0] + (values[1] - values[0]) * (target - lower_index)

        periods = {
            period: {
                **counts[period],
                "on_time_percent": round(
                    counts[period]["on_time"] / counts[period]["observed"] * 100, 3
                ),
            }
            for period in PERIODS
        }
        on_time = sum(item["on_time"] for item in periods.values())
        routes = {
            str(route): {"observed": int(observed), "on_time": int(on_time_count),
                         "on_time_percent": round(on_time_count / observed * 100, 3)}
            for route, observed, on_time_count in db.execute(
                f"SELECT route, count(*), sum(delay BETWEEN {EARLY} AND {LATE}) "
                f"FROM arrivals WHERE {strict_where} GROUP BY route ORDER BY route"
            )
        }
        if sum(item["observed"] for item in routes.values()) != strict_total:
            raise RuntimeError("route event totals differ from strict total")
        if sum(histogram.values()) != strict_total:
            raise RuntimeError("distribution does not sum to strict observations")
        return {
            "window_start_utc": "2026-11-20T10:12:00Z",
            "window_end_utc": "2026-11-27T10:12:00Z",
            "source_hours": len(files),
            "deduplicated_arrival_events": total,
            "strict_observed": strict_total,
            "on_time_definition_seconds": [EARLY, LATE],
            "on_time_count": on_time,
            "on_time_percent": round(on_time / strict_total * 100, 3),
            "delay_median_seconds": quantile(0.5),
            "delay_p90_seconds": quantile(0.9),
            "periods": periods,
            "routes": routes,
            "delay_distribution": dict(sorted(histogram.items())),
        }
    finally:
        db.close()
        database.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not str(args.output.resolve()).upper().startswith("D:\\"):
        raise ValueError("output must be on D")
    document = measure(args.event_dir, args.output.with_suffix(".sqlite"))
    content = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(content)
    print(json.dumps({"result_sha256": hashlib.sha256(content).hexdigest(),
                      "result_bytes": len(content),
                      "strict_observed": document["strict_observed"],
                      "on_time_percent": document["on_time_percent"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
