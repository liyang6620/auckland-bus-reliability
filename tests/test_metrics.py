import pytest

from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import calculate_gold


def arrival(trip: str, at: int, delay: int, service_date: str = "") -> ObservedArrival:
    return ObservedArrival(
        trip,
        "70",
        0,
        "stop",
        1,
        at,
        delay,
        at - delay,
        "trip_update_time_elapsed",
        "high",
        at,
        trip_start_date=service_date,
    )


def low_confidence_arrival(trip: str, at: int, delay: int) -> ObservedArrival:
    row = arrival(trip, at, delay)
    return ObservedArrival(
        row.trip_id,
        row.route_id,
        row.direction_id,
        row.stop_id,
        row.stop_sequence,
        row.actual_arrival_time,
        row.arrival_delay,
        row.scheduled_arrival_time,
        "trip_update_passed_stop",
        "medium",
        row.confirmed_at,
    )


def test_gold_reports_coverage_delay_and_headway() -> None:
    rows = calculate_gold(
        [arrival("a", 100, 10), arrival("b", 400, 20)],
        {("70", 0, "stop"): 4},
    )
    assert len(rows) == 1
    assert rows[0].coverage == 0.5
    assert rows[0].median_delay_seconds == 15.0
    assert rows[0].median_headway_seconds == 300.0


def test_sequence_advanced_prediction_is_excluded_from_primary_metrics() -> None:
    rows = calculate_gold(
        [arrival("a", 100, 10), low_confidence_arrival("b", 400, -240)],
        {("70", 0, "stop"): 2},
    )
    assert rows[0].observed_count == 1
    assert rows[0].low_confidence_count == 1
    assert rows[0].coverage == 0.5
    assert rows[0].median_delay_seconds == 10.0
    assert rows[0].median_headway_seconds is None


def test_implausible_delay_is_excluded_from_primary_metrics() -> None:
    rows = calculate_gold(
        [arrival("a", 100, 10), arrival("b", 400, -6861)],
        {("70", 0, "stop"): 2},
    )
    assert rows[0].observed_count == 1
    assert rows[0].low_confidence_count == 1
    assert rows[0].median_delay_seconds == 10.0


def test_headway_does_not_cross_service_day() -> None:
    rows = calculate_gold(
        [
            arrival("a", 100, 10, "20261121"),
            arrival("b", 400, 20, "20261121"),
            arrival("c", 86400, 30, "20261122"),
            arrival("d", 86760, 40, "20261122"),
        ],
        {("70", 0, "stop"): 4},
    )
    assert rows[0].median_headway_seconds == 330.0


def test_headway_excludes_long_no_service_gap() -> None:
    rows = calculate_gold(
        [
            arrival("a", 100, 10, "20261121"),
            arrival("b", 400, 20, "20261121"),
            arrival("c", 20_000, 30, "20261121"),
        ],
        {("70", 0, "stop"): 3},
    )
    assert rows[0].median_headway_seconds == 300.0


def test_gold_uses_static_route_and_stop_names() -> None:
    rows = calculate_gold(
        [arrival("a", 100, 10)],
        {("70", 0, "stop"): 1},
        route_names={"70": "70"},
        stop_names={"stop": "Britomart Transport Centre"},
        direction_labels={("70", 0): "Botany"},
        platform_codes={"stop": "B"},
        gtfs_version="sha256:test",
    )
    assert rows[0].route_short_name == "70"
    assert rows[0].stop_name == "Britomart Transport Centre"
    assert rows[0].direction_label == "Botany"
    assert rows[0].platform_code == "B"
    assert rows[0].gtfs_version == "sha256:test"
    assert rows[0].time_period == "All periods"


def test_observed_cannot_exceed_eligible() -> None:
    with pytest.raises(ValueError, match="exceeds eligible"):
        calculate_gold([arrival("a", 100, 10), arrival("b", 400, 20)], {("70", 0, "stop"): 1})
