#!/usr/bin/env python3
"""Compute UTC-day and Auckland-period coverage with bounded D-drive storage."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from aklbus.core.metrics import time_period

START = int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp())
PERIODS = ("AM peak", "Interpeak", "PM peak", "Evening/overnight")


def _day(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d")


def summarize(
    events: Path, config: Path, database: Path, *, timetable_only: bool = False
) -> dict[str, object]:
    if not str(database.resolve()).upper().startswith("D:\\"):
        raise ValueError("temporary database must stay on D drive")
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    route_ids: set[str] | None = None
    if timetable_only:
        with zipfile.ZipFile(config / "gtfs.zip") as archive:
            route_ids = {
                row["route_id"] for row in csv.DictReader(
                    io.TextIOWrapper(archive.open("routes.txt"), encoding="utf-8-sig")
                )
            }
    db = sqlite3.connect(database)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute("""CREATE TABLE eligible (
            day TEXT, trip TEXT, service_day TEXT, seq INTEGER, route TEXT,
            direction INTEGER, stop TEXT, period TEXT,
            PRIMARY KEY (trip,service_day,seq,route,direction,stop,period)
        ) WITHOUT ROWID""")
        db.execute("""CREATE TABLE arrivals (
            day TEXT, trip TEXT, service_day TEXT, seq INTEGER, route TEXT,
            direction INTEGER, stop TEXT, period TEXT, strict INTEGER,
            PRIMARY KEY (trip,service_day,seq)
        ) WITHOUT ROWID""")
        for archive in sorted(config.glob("eligible-*.zip")):
            member = archive.stem + ".jsonl"
            with zipfile.ZipFile(archive) as zipped, zipped.open(member) as handle:
                batch = []
                for line in handle:
                    row = json.loads(line)
                    if route_ids is not None and row["route_id"] not in route_ids:
                        continue
                    epoch = int(row["scheduled_arrival_time"])
                    if START <= epoch < END:
                        batch.append((_day(epoch), row["trip_id"], row["trip_start_date"],
                                      row["stop_sequence"], row["route_id"],
                                      row["direction_id"], row["stop_id"], row["time_period"]))
                    if len(batch) >= 4096:
                        db.executemany(
                            "INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?,?)", batch
                        )
                        batch.clear()
                if batch:
                    db.executemany("INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?,?)", batch)
            db.commit()

        hours = 0
        for path in sorted(events.rglob("*.jsonl.gz")):
            if len(path.name) != 19 or not path.name[:10].isdecimal():
                continue
            hours += 1
            eligible_batch = []
            arrival_batch = []
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    row = json.loads(line)
                    kind = row.get("record_type")
                    if kind == "eligible":
                        if route_ids is not None and row["route_id"] not in route_ids:
                            continue
                        epoch = int(row["eligibility_epoch"])
                        if START <= epoch < END:
                            eligible_batch.append((
                                _day(epoch), row["trip_id"], row["trip_start_date"],
                                row["stop_sequence"], row["route_id"], row["direction_id"],
                                row["stop_id"], row["time_period"],
                            ))
                        if len(eligible_batch) >= 4096:
                            db.executemany(
                                "INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?,?)",
                                eligible_batch,
                            )
                            eligible_batch.clear()
                    elif kind == "arrival":
                        if route_ids is not None and row["route_id"] not in route_ids:
                            continue
                        epoch = int(row["confirmed_at"])
                        if START <= epoch < END:
                            strict = int(
                                row["source"] == "trip_update_time_elapsed"
                                and row["confidence"] == "high"
                                and -1800 <= int(row["arrival_delay"]) <= 7200
                            )
                            arrival_batch.append((
                                _day(epoch), row["trip_id"], row["trip_start_date"],
                                row["stop_sequence"], row["route_id"], row["direction_id"],
                                row["stop_id"], time_period(int(
                                    row.get("scheduled_arrival_time") or epoch
                                )), strict,
                            ))
                        if len(arrival_batch) >= 4096:
                            db.executemany(
                                "INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?,?)",
                                arrival_batch,
                            )
                            arrival_batch.clear()
            if eligible_batch:
                db.executemany("INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?,?)",
                               eligible_batch)
            if arrival_batch:
                db.executemany("INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?,?)",
                               arrival_batch)
            db.commit()

        # The public contract uses the maximum of candidate and strict-arrival
        # counts for each route/direction/stop/period group.
        query = """WITH pieces AS (
          SELECT day,route,direction,stop,period,count(*) AS eligible,0 AS strict
          FROM eligible GROUP BY day,route,direction,stop,period
          UNION ALL
          SELECT day,route,direction,stop,period,0,count(*)
          FROM arrivals WHERE strict=1 GROUP BY day,route,direction,stop,period
        ), groups AS (
          SELECT day,period,route,direction,stop,
                 sum(eligible) AS eligible,sum(strict) AS strict
          FROM pieces GROUP BY day,period,route,direction,stop
        )
        SELECT day,period,
               sum(CASE WHEN eligible>strict THEN eligible ELSE strict END),
               sum(strict)
        FROM groups GROUP BY day,period ORDER BY day,period"""
        cells = [(day, period, int(eligible), int(strict)) for day, period, eligible, strict
                 in db.execute(query)]
        event_counts = db.execute(
            "SELECT count(*),sum(strict) FROM arrivals"
        ).fetchone()
        return {"source_hours": hours, "timetable_only": timetable_only,
                "events": int(event_counts[0]),
                "strict_events": int(event_counts[1] or 0),
                "cells": [{"utc_day": day, "time_period": period,
                           "eligible": eligible, "strict_observed": strict,
                           "coverage": round(strict / eligible, 6) if eligible else 0}
                          for day, period, eligible, strict in cells]}
    finally:
        db.close()
        database.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timetable-only", action="store_true")
    args = parser.parse_args()
    if not str(args.output.resolve()).upper().startswith("D:\\"):
        raise ValueError("stats output must stay on D drive")
    result = summarize(args.event_dir, args.config, args.output.with_suffix(".sqlite"),
                       timetable_only=args.timetable_only)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"source_hours": result["source_hours"],
                      "events": result["events"], "strict_events": result["strict_events"],
                      "daily_period_cells": len(result["cells"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
