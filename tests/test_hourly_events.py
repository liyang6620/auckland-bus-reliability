from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone

import pytest
from google.transit import gtfs_realtime_pb2

from aklbus.adapters.event_file import parse_event_file
from aklbus.adapters.hourly_events import build_hour, state_after_hour, tracker_from_state
from aklbus.core.parsing import decode_combined_feed


def feed(timestamp: int, stops: list[tuple[int, int]]) -> bytes:
    message = gtfs_realtime_pb2.FeedMessage()
    message.header.gtfs_realtime_version = "2.0"
    message.header.timestamp = timestamp
    entity = message.entity.add()
    entity.id = "one"
    entity.trip_update.trip.trip_id = "trip"
    entity.trip_update.trip.start_date = "20261122"
    for sequence, arrival in stops:
        item = entity.trip_update.stop_time_update.add()
        item.stop_sequence = sequence
        item.stop_id = f"stop-{sequence}"
        item.arrival.time = arrival
        item.arrival.delay = 10
    return message.SerializeToString()


def test_hourly_builder_streams_arrivals_and_deduplicated_candidates(tmp_path) -> None:
    first = int(datetime(2026, 11, 21, 18, 0, tzinfo=timezone.utc).timestamp())
    hour = "2026112118"
    output = tmp_path / "events.jsonl.gz"
    tracker = tracker_from_state(None, "gtfs-test")
    result = build_hour(
        hour,
        [(feed(first, [(1, first - 5), (2, first + 120)]), first),
         (feed(first + 60, [(3, first + 180)]), first + 60)],
        tracker=tracker, trip_metadata={"trip": ("70", 0)}, destination=output,
    )
    with gzip.open(output, "rt", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    parsed = parse_event_file(output.read_bytes(), hour)
    assert result.snapshot_count == 2
    assert result.update_count == 3
    assert result.observed_count == 2
    assert result.eligible_count == 3
    assert [row["record_type"] for row in rows] == [
        "header", "arrival", "arrival", "eligible", "eligible", "eligible", "footer"
    ]
    assert {row["confidence"] for row in rows if row["record_type"] == "arrival"} == {
        "high", "medium"
    }
    assert rows[-1]["update_count"] == 3
    assert len(parsed.arrivals) == 2
    assert len(parsed.eligible) == 3
    state = state_after_hour(tracker, hour)
    resumed = tracker_from_state(state, "gtfs-test")
    assert resumed.observed == ()
    assert resumed.dump_compact_state()["version"] == 2
    assert len(resumed.dump_compact_state()["seen"]) == 2
    repeated = decode_combined_feed(
        feed(first + 120, [(1, first - 5)]), trip_metadata={"trip": ("70", 0)}
    )
    assert resumed.ingest(repeated) == ()
    with pytest.raises(ValueError, match="GTFS version"):
        tracker_from_state(state, "different")


def test_hourly_builder_rejects_wrong_hour_without_replacing_destination(tmp_path) -> None:
    output = tmp_path / "events.jsonl.gz"
    output.write_bytes(b"previous")
    tracker = tracker_from_state(None, "gtfs-test")
    with pytest.raises(ValueError, match="outside selected hour"):
        build_hour(
            "2026112118", [(feed(100, [(1, 95)]), None)], tracker=tracker,
            trip_metadata={"trip": ("70", 0)}, destination=output,
        )
    assert output.read_bytes() == b"previous"


def test_hourly_builder_accepts_small_feed_timestamp_lag_at_boundary(tmp_path) -> None:
    hour = "2026112219"
    start = int(datetime(2026, 11, 22, 19, tzinfo=timezone.utc).timestamp())
    result = build_hour(
        hour, [(feed(start - 3, [(1, start - 5)]), start)],
        tracker=tracker_from_state(None, "gtfs-test"),
        trip_metadata={"trip": ("70", 0)},
        destination=tmp_path / "events.jsonl.gz",
    )
    assert result.snapshot_count == 1
