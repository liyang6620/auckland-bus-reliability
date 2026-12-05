"""Stream raw AT snapshots into compact, replayable arrival evidence."""

from __future__ import annotations

import gzip
import json
import os
import sqlite3
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aklbus.core.contracts import Snapshot
from aklbus.core.metrics import time_period
from aklbus.core.observed_arrivals import ObservedArrivalTracker
from aklbus.core.parsing import decode_combined_feed
from aklbus.core.quality import metric_candidate_rejection

NZ = ZoneInfo("Pacific/Auckland")
FORMAT_VERSION = 1


@dataclass(frozen=True)
class HourResult:
    hour: str
    snapshot_count: int
    update_count: int
    observed_count: int
    eligible_count: int
    event_bytes: int


def _line(record: dict[str, object]) -> bytes:
    return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _candidate_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.execute("PRAGMA cache_size=-16384")
    db.execute(
        """CREATE TABLE candidate (
        trip_id TEXT NOT NULL, trip_start_date TEXT NOT NULL,
        stop_sequence INTEGER NOT NULL, route_id TEXT NOT NULL,
        direction_id INTEGER NOT NULL, stop_id TEXT NOT NULL,
        time_period TEXT NOT NULL, eligibility_epoch INTEGER NOT NULL,
        PRIMARY KEY (trip_id, trip_start_date, stop_sequence,
                     route_id, direction_id, stop_id, time_period, eligibility_epoch)
        ) WITHOUT ROWID"""
    )
    return db


def build_hour(
    hour: str,
    snapshots: Iterable[tuple[bytes, int | None]],
    *,
    tracker: ObservedArrivalTracker,
    trip_metadata: Mapping[str, tuple[str, int]],
    destination: Path,
    on_snapshot: Callable[[Snapshot], None] | None = None,
) -> HourResult:
    """Write one deterministic gzip file; hold only one decoded snapshot in memory."""
    if len(hour) != 10 or not hour.isdecimal():
        raise ValueError("hour must be YYYYMMDDHH UTC")
    hour_start = int(datetime.strptime(hour, "%Y%m%d%H").replace(
        tzinfo=timezone.utc
    ).timestamp())
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        candidate_db = _candidate_db(Path(scratch) / "candidates.sqlite")
        temporary = Path(scratch) / "events.jsonl.gz"
        snapshots_seen = updates_seen = observed_seen = 0
        try:
            with temporary.open("wb") as raw, gzip.GzipFile(
                fileobj=raw, mode="wb", compresslevel=6, mtime=0, filename=""
            ) as output:
                output.write(_line({"record_type": "header", "version": FORMAT_VERSION,
                                    "utc_hour": hour}))
                for payload, captured_at in snapshots:
                    snapshot = decode_combined_feed(
                        payload, captured_at=captured_at, trip_metadata=trip_metadata
                    )
                    if not hour_start - 120 <= snapshot.feed_timestamp < hour_start + 3600 + 120:
                        raise ValueError("snapshot feed timestamp falls outside selected hour")
                    if on_snapshot is not None:
                        on_snapshot(snapshot)
                    snapshots_seen += 1
                    updates_seen += len(snapshot.updates)
                    for item in tracker.ingest(snapshot):
                        output.write(_line({"record_type": "arrival", **asdict(item)}))
                        observed_seen += 1
                    candidates = []
                    for update in snapshot.updates:
                        if metric_candidate_rejection(update) is not None:
                            continue
                        period = time_period(
                            update.scheduled_arrival_time or snapshot.feed_timestamp
                        )
                        epoch = update.scheduled_arrival_time or snapshot.feed_timestamp
                        candidates.append((
                            update.trip_id, update.trip_start_date, update.stop_sequence,
                            update.route_id, update.direction_id, update.stop_id, period,
                            epoch,
                        ))
                    candidate_db.executemany(
                        "INSERT OR IGNORE INTO candidate VALUES (?,?,?,?,?,?,?,?)", candidates
                    )
                candidate_db.commit()
                eligible_count = int(
                    candidate_db.execute("SELECT COUNT(*) FROM candidate").fetchone()[0]
                )
                for row in candidate_db.execute("SELECT * FROM candidate ORDER BY 1,2,3,4,5,6,7,8"):
                    output.write(_line(dict(zip(
                        ("trip_id", "trip_start_date", "stop_sequence", "route_id",
                         "direction_id", "stop_id", "time_period", "eligibility_epoch"),
                        row, strict=True
                    )) | {"record_type": "eligible"}))
                output.write(_line({"record_type": "footer", "snapshot_count": snapshots_seen,
                                    "update_count": updates_seen, "observed_count": observed_seen,
                                    "eligible_count": eligible_count}))
            os.replace(temporary, destination)
        finally:
            candidate_db.close()
    return HourResult(hour, snapshots_seen, updates_seen, observed_seen,
                      eligible_count, destination.stat().st_size)


def state_after_hour(tracker: ObservedArrivalTracker, hour: str) -> bytes:
    """Serialize the cross-hour tracker state after pruning old service days."""
    end = datetime.strptime(hour, "%Y%m%d%H").replace(tzinfo=ZoneInfo("UTC"))
    end += timedelta(hours=1)
    service_date = (end.astimezone(NZ).date() - timedelta(days=1)).strftime("%Y%m%d")
    tracker.prune_before(service_date, int(end.timestamp()) - 36 * 3600)
    return gzip.compress(
        json.dumps(tracker.dump_compact_state(), sort_keys=True, separators=(",", ":")).encode(),
        compresslevel=6, mtime=0,
    )


def tracker_from_state(document: bytes | None, gtfs_version: str) -> ObservedArrivalTracker:
    if document is None:
        return ObservedArrivalTracker(gtfs_version=gtfs_version)
    tracker = ObservedArrivalTracker.from_state(json.loads(gzip.decompress(document)))
    if tracker.dump_compact_state()["gtfs_version"] != gtfs_version:
        raise ValueError("GTFS version changed; a controlled state migration is required")
    return tracker
