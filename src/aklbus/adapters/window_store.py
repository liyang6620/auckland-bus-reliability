"""Disk-backed exact seven-day gold aggregation with bounded Python memory."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import calculate_gold, time_period

Candidate = tuple[str, str, int, str, int, str, str]


def window_bounds(mode: str, last_hour: str) -> tuple[int, int]:
    if mode == "fixed":
        return (
            int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp()),
            int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp()),
        )
    if mode != "rolling":
        raise ValueError("unsupported gold window mode")
    end = datetime.strptime(last_hour, "%Y%m%d%H").replace(
        tzinfo=timezone.utc
    ) + timedelta(hours=1)
    return int((end - timedelta(days=7)).timestamp()), int(end.timestamp())


class WindowStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        self.connection.execute("PRAGMA cache_size=-32768")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS eligible (
            trip_id TEXT, service_day TEXT, sequence INTEGER, route TEXT,
            direction INTEGER, stop TEXT, period TEXT,
            PRIMARY KEY (trip_id, service_day, sequence, route, direction, stop, period)
            ) WITHOUT ROWID"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS arrivals (
            trip_id TEXT, service_day TEXT, sequence INTEGER, route TEXT,
            direction INTEGER, stop TEXT, period TEXT, payload TEXT,
            PRIMARY KEY (trip_id, service_day, sequence)
            ) WITHOUT ROWID"""
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS arrival_group ON arrivals(route,direction,stop,period)"
        )

    def add_candidates(self, candidates: Iterable[Candidate]) -> None:
        batch = []
        for candidate in candidates:
            batch.append(candidate)
            if len(batch) >= 4096:
                self.connection.executemany(
                    "INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?)", batch
                )
                batch.clear()
        if batch:
            self.connection.executemany(
                "INSERT OR IGNORE INTO eligible VALUES (?,?,?,?,?,?,?)", batch
            )
        self.connection.commit()

    def add_arrivals(self, arrivals: Iterable[ObservedArrival]) -> None:
        batch = []
        for item in arrivals:
            batch.append((
                item.trip_id, item.trip_start_date, item.stop_sequence,
                item.route_id, item.direction_id, item.stop_id,
                time_period(item.scheduled_arrival_time or item.confirmed_at),
                json.dumps(asdict(item), sort_keys=True, separators=(",", ":")),
            ))
            if len(batch) >= 4096:
                self.connection.executemany(
                    "INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?)", batch
                )
                batch.clear()
        if batch:
            self.connection.executemany(
                "INSERT OR IGNORE INTO arrivals VALUES (?,?,?,?,?,?,?,?)", batch
            )
        self.connection.commit()

    def iter_gold(self, display: dict[str, object]) -> Iterator[dict[str, object]]:
        directions = {
            (route, int(direction)): str(label)
            for key, label in display.get("directions", {}).items()
            for route, direction in [key.rsplit("|", 1)]
        }
        groups = self.connection.execute(
            """SELECT route,direction,stop,period,max(eligible_count) FROM (
            SELECT route,direction,stop,period,count(*) AS eligible_count FROM eligible
            GROUP BY route,direction,stop,period
            UNION ALL
            SELECT route,direction,stop,period,0 FROM arrivals
            GROUP BY route,direction,stop,period
            ) GROUP BY route,direction,stop,period ORDER BY 1,2,3,4"""
        )
        for route, direction, stop, period, eligible_count in groups:
            key = (route, direction, stop, period)
            items = [ObservedArrival(**json.loads(row[0])) for row in self.connection.execute(
                """SELECT payload FROM arrivals WHERE route=? AND direction=?
                AND stop=? AND period=?""", key
            )]
            result = calculate_gold(
                items, {key: max(int(eligible_count), len(items))},
                route_names=display.get("routes", {}),
                stop_names=display.get("stops", {}),
                direction_labels=directions,
                platform_codes=display.get("platforms", {}),
                gtfs_version=display.get("gtfs_version", "unknown"),
            )
            if result:
                yield result[0].as_row()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> WindowStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
