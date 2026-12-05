#!/usr/bin/env python3
"""Derive bus-only M3 story numbers from the verified fixed-window events.

Uses a D-drive SQLite scratch database to deduplicate scheduled visits and
strict observations. Source gold is never modified.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from aklbus.core.metrics import time_period

START = int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp())
HOUR = re.compile(r"^\d{10}\.jsonl\.gz$")
PERIODS = ("AM peak", "Interpeak", "PM peak", "Evening/overnight")
BIN_ORDER = (
    "early_more_than_5_minutes", "early_5_to_1_minutes",
    "on_time_-1_to_+5_minutes", "late_5_to_15_minutes",
    "late_15_to_30_minutes", "late_more_than_30_minutes",
)


def rows(archive: zipfile.ZipFile, name: str):  # noqa: ANN201
    return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig"))


def position(sequence: int, bounds: tuple[int, int] | None) -> str:
    if bounds is None:
        return "unknown"
    first, last = bounds
    if sequence == first:
        return "first"
    if sequence == last:
        return "final"
    return "intermediate"


def collect(events: Path, config: Path, dbpath: Path) -> dict[str, object]:
    if not str(dbpath.resolve()).upper().startswith("D:\\"):
        raise ValueError("scratch database must stay on D")
    dbpath.parent.mkdir(parents=True, exist_ok=True)
    dbpath.unlink(missing_ok=True)
    with zipfile.ZipFile(config / "gtfs.zip") as gtfs:
        route_modes = {row["route_id"]: row["route_type"] for row in rows(gtfs, "routes.txt")}
        trip_routes = {row["trip_id"]: row["route_id"] for row in rows(gtfs, "trips.txt")}
        bounds: dict[str, tuple[int, int]] = {}
        for row in rows(gtfs, "stop_times.txt"):
            trip = row["trip_id"]
            if route_modes.get(trip_routes.get(trip, "")) != "3":
                continue
            seq = int(row["stop_sequence"])
            old = bounds.get(trip)
            bounds[trip] = (min(old[0], seq), max(old[1], seq)) if old else (seq, seq)
    bus_routes = {route for route, mode in route_modes.items() if mode == "3"}
    db = sqlite3.connect(dbpath)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute("""CREATE TABLE eligible(
            trip TEXT,day TEXT,seq INTEGER,route TEXT,direction INTEGER,stop TEXT,period TEXT,
            position TEXT,PRIMARY KEY(trip,day,seq,route,direction,stop,period)
        ) WITHOUT ROWID""")
        db.execute("""CREATE TABLE arrivals(
            trip TEXT,day TEXT,seq INTEGER,route TEXT,direction INTEGER,stop TEXT,
            period TEXT,delay INTEGER,position TEXT,source TEXT,confidence TEXT,
            PRIMARY KEY(trip,day,seq)
        ) WITHOUT ROWID""")

        def insert_eligible(batch: list[tuple[object, ...]]) -> None:
            if batch:
                db.executemany("INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?,?)", batch)
                batch.clear()

        for archive_path in sorted(config.glob("eligible-*.zip")):
            with zipfile.ZipFile(archive_path) as archive:
                batch = []
                with archive.open(archive_path.stem + ".jsonl") as handle:
                    for line in handle:
                        row = json.loads(line)
                        if row["route_id"] not in bus_routes:
                            continue
                        epoch = int(row["scheduled_arrival_time"])
                        if not START <= epoch < END:
                            continue
                        trip = str(row["trip_id"])
                        seq = int(row["stop_sequence"])
                        batch.append((trip, row["trip_start_date"], seq, row["route_id"],
                                      int(row["direction_id"]), row["stop_id"],
                                      row["time_period"], position(seq, bounds.get(trip))))
                        if len(batch) >= 4096:
                            insert_eligible(batch)
                insert_eligible(batch)
            db.commit()
        files = sorted(path for path in events.rglob("*.jsonl.gz") if HOUR.fullmatch(path.name))
        if len(files) != 169:
            raise ValueError("expected 169 verified event hours")
        for path in files:
            eligible_batch = []
            arrival_batch = []
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    row = json.loads(line)
                    if row.get("route_id") not in bus_routes:
                        continue
                    trip = str(row["trip_id"])
                    seq = int(row["stop_sequence"])
                    pos = position(seq, bounds.get(trip))
                    if row.get("record_type") == "eligible":
                        if START <= int(row["eligibility_epoch"]) < END:
                            eligible_batch.append((trip, row["trip_start_date"], seq,
                                                   row["route_id"], int(row["direction_id"]),
                                                   row["stop_id"], row["time_period"], pos))
                        if len(eligible_batch) >= 4096:
                            insert_eligible(eligible_batch)
                    elif row.get("record_type") == "arrival":
                        epoch = int(row["confirmed_at"])
                        if START <= epoch < END:
                            arrival_batch.append((trip, row["trip_start_date"], seq,
                                                  row["route_id"], int(row["direction_id"]),
                                                  row["stop_id"], time_period(int(
                                                      row.get("scheduled_arrival_time") or epoch
                                                  )), int(row["arrival_delay"]), pos,
                                                  row["source"], row["confidence"]))
                        if len(arrival_batch) >= 4096:
                            db.executemany(
                                "INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                arrival_batch,
                            )
                            arrival_batch.clear()
            insert_eligible(eligible_batch)
            if arrival_batch:
                db.executemany("INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                               arrival_batch)
            db.commit()
        strict = (
            "source='trip_update_time_elapsed' AND confidence='high' "
            "AND delay BETWEEN -1800 AND 7200"
        )
        eligible_positions = {str(k): int(n) for k, n in db.execute(
            "SELECT position,count(*) FROM eligible GROUP BY position"
        )}
        observed_positions = {str(k): int(n) for k, n in db.execute(
            f"SELECT position,count(*) FROM arrivals WHERE {strict} GROUP BY position"
        )}
        eligible_total = sum(eligible_positions.values())
        observed_total = sum(observed_positions.values())
        # The fixed-gold adapter uses max(static candidates, all arrivals) for
        # each route × direction × stop × period, including low-confidence arrivals.
        # Reproduce that denominator adjustment, assigning the extra candidates
        # to the GTFS trip position of their source arrival group.
        db.execute("""CREATE TEMP TABLE arrival_groups AS
            SELECT route,direction,stop,period,count(*) AS n,
                   min(position) AS position FROM arrivals
            GROUP BY route,direction,stop,period""")
        db.execute("""CREATE TEMP TABLE eligible_groups AS
            SELECT route,direction,stop,period,count(*) AS n FROM eligible
            GROUP BY route,direction,stop,period""")
        excess = 0
        for pos, arrivals, candidates in db.execute("""
            SELECT a.position,a.n,coalesce(e.n,0) FROM arrival_groups a
            LEFT JOIN eligible_groups e USING(route,direction,stop,period)
            WHERE a.n > coalesce(e.n,0)"""):
            add = int(arrivals) - int(candidates)
            eligible_positions[str(pos)] = eligible_positions.get(str(pos), 0) + add
            excess += add
        eligible_total += excess
        if (eligible_total, observed_total) != (2_895_407, 1_052_604):
            raise ValueError(
                f"PM bus totals differ: eligible={eligible_total}, observed={observed_total}"
            )
        periods: dict[str, dict[str, int]] = defaultdict(lambda: {"observed": 0, "on_time": 0})
        histogram: Counter[str] = Counter()
        position_early_late: dict[str, Counter[str]] = defaultdict(Counter)
        for period, pos, delay, count in db.execute(
            f"SELECT period,position,delay,count(*) FROM arrivals WHERE {strict} "
            "GROUP BY period,position,delay ORDER BY period,position,delay"
        ):
            n = int(count)
            d = int(delay)
            periods[str(period)]["observed"] += n
            if d < -300:
                bucket = BIN_ORDER[0]
            elif d < -60:
                bucket = BIN_ORDER[1]
            elif d <= 300:
                bucket = BIN_ORDER[2]
                periods[str(period)]["on_time"] += n
            elif d <= 900:
                bucket = BIN_ORDER[3]
            elif d <= 1800:
                bucket = BIN_ORDER[4]
            else:
                bucket = BIN_ORDER[5]
            histogram[bucket] += n
            if d < -60:
                position_early_late[str(pos)]["early"] += n
            elif d > 300:
                position_early_late[str(pos)]["late"] += n
            else:
                position_early_late[str(pos)]["on_time"] += n
        all_early = sum(v["early"] for v in position_early_late.values())
        all_late = sum(v["late"] for v in position_early_late.values())
        ex_final_early = all_early - position_early_late["final"]["early"]
        ex_final_late = all_late - position_early_late["final"]["late"]
        return {
            "source_hours": len(files), "mode": "bus", "route_type": "3",
            "eligible_count": eligible_total, "strict_observed": observed_total,
            "periods": {
                name: {**periods[name], "on_time_percent": round(
                    periods[name]["on_time"] / periods[name]["observed"] * 100, 3
                )} for name in PERIODS
            },
            "distribution": {name: histogram[name] for name in BIN_ORDER},
            "position_coverage": {
                key: {"eligible": eligible_positions.get(key, 0),
                      "observed": observed_positions.get(key, 0),
                      "percent": round(observed_positions.get(key, 0) /
                                       eligible_positions[key] * 100, 3)}
                for key in ("first", "intermediate", "final")
            } | {"all": {"eligible": eligible_total, "observed": observed_total,
                          "percent": round(observed_total / eligible_total * 100, 3)}},
            "early_late": {
                "all": {"early": all_early, "late": all_late,
                        "denominator": observed_total},
                "excluding_final": {"early": ex_final_early, "late": ex_final_late,
                                    "denominator": observed_total -
                                    observed_positions.get("final", 0)},
            },
            "trip_bounds_missing": {"eligible": eligible_positions.get("unknown", 0),
                                    "observed": observed_positions.get("unknown", 0)},
        }
    finally:
        db.close()
        dbpath.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = collect(args.events, args.config, args.output.with_suffix(".sqlite"))
    content = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(content)
    print(json.dumps({"sha256": hashlib.sha256(content).hexdigest(),
                      "bytes": len(content), "eligible": result["eligible_count"],
                      "strict": result["strict_observed"]}))


if __name__ == "__main__":
    main()
