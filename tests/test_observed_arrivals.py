import pytest

from aklbus.core.contracts import Snapshot, StopUpdate
from aklbus.core.observed_arrivals import ObservedArrivalTracker


def update(sequence: int, arrival_time: int) -> StopUpdate:
    return StopUpdate("t", "r", 0, f"s{sequence}", sequence, arrival_time, 5)


def test_elapsed_arrival_is_observed_but_future_arrival_is_not() -> None:
    tracker = ObservedArrivalTracker()
    tracker.ingest(Snapshot(100, 100, (update(1, 95), update(2, 120))))
    assert [(row.stop_sequence, row.source) for row in tracker.observed] == [
        (1, "trip_update_time_elapsed")
    ]


def test_later_sequence_finalizes_last_prediction() -> None:
    tracker = ObservedArrivalTracker()
    tracker.ingest(Snapshot(100, 100, (update(1, 110), update(2, 120))))
    tracker.ingest(Snapshot(105, 105, (update(2, 120),)))
    assert [(row.stop_sequence, row.source) for row in tracker.observed] == [
        (1, "trip_update_passed_stop")
    ]


def test_trip_disappearance_alone_is_not_proof() -> None:
    tracker = ObservedArrivalTracker()
    tracker.ingest(Snapshot(100, 100, (update(1, 110),)))
    tracker.ingest(Snapshot(105, 105, ()))
    assert tracker.observed == ()


def test_middle_stop_disappearance_with_later_sequence_is_proof() -> None:
    tracker = ObservedArrivalTracker()
    tracker.ingest(Snapshot(100, 100, (update(1, 130), update(2, 140), update(3, 150))))
    tracker.ingest(Snapshot(105, 105, (update(1, 130), update(3, 150))))
    assert [(row.stop_sequence, row.source) for row in tracker.observed] == [
        (2, "trip_update_passed_stop")
    ]


def test_invalid_identity_is_not_a_metric_candidate() -> None:
    tracker = ObservedArrivalTracker()
    invalid = StopUpdate("t", "", -1, "s", 1, 90, 5)
    tracker.ingest(Snapshot(100, 100, (invalid,)))
    assert tracker.observed == ()


def test_invalid_feed_timestamp_fails_closed() -> None:
    tracker = ObservedArrivalTracker()
    with pytest.raises(ValueError, match="feed_timestamp"):
        tracker.ingest(Snapshot(0, 1, (update(1, 1),)))


def test_tracker_state_preserves_confirmation_across_runs() -> None:
    first = StopUpdate("t", "r", 0, "s1", 1, 110, 5, trip_start_date="20261123")
    second = StopUpdate("t", "r", 0, "s2", 2, 120, 5, trip_start_date="20261123")
    tracker = ObservedArrivalTracker(gtfs_version="test")
    tracker.ingest(Snapshot(100, 100, (first, second)))
    resumed = ObservedArrivalTracker.from_state(tracker.dump_state())
    observed = resumed.ingest(Snapshot(105, 105, (second,)))
    assert [(item.stop_sequence, item.source) for item in observed] == [
        (1, "trip_update_passed_stop")
    ]
    assert resumed.dump_state()["gtfs_version"] == "test"


def test_tracker_prunes_old_service_day() -> None:
    tracker = ObservedArrivalTracker()
    old = StopUpdate("old", "r", 0, "s1", 1, 90, 5, trip_start_date="20261120")
    new = StopUpdate("new", "r", 0, "s1", 1, 100, 5, trip_start_date="20261123")
    tracker.ingest(Snapshot(100, 100, (old, new)))
    tracker.prune_before("20261122", 0)
    assert {item["trip_id"] for item in tracker.dump_state()["latest"]} == {"new"}
