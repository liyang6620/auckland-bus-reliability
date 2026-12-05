from __future__ import annotations

from aklbus.adapters.window_store import WindowStore
from aklbus.core.contracts import ObservedArrival
from aklbus.core.metrics import calculate_gold


def test_disk_backed_gold_matches_core_and_deduplicates_candidates(tmp_path) -> None:
    candidate = ("trip-1", "20261122", 1, "70", 0, "stop", "AM peak")
    first = ObservedArrival(
        trip_id="trip-1", trip_start_date="20261122", route_id="70",
        direction_id=0, stop_id="stop", stop_sequence=1,
        actual_arrival_time=1795284030, arrival_delay=30,
        scheduled_arrival_time=1795284000,
        source="trip_update_time_elapsed", confidence="high",
        confirmed_at=1795284060,
    )
    display = {"routes": {"70": "70"}, "stops": {"stop": "Example"}}
    with WindowStore(tmp_path / "window.sqlite") as window:
        window.add_candidates([candidate, candidate])
        window.add_arrivals([first, first])
        rows = list(window.iter_gold(display))
    expected = calculate_gold(
        [first], {("70", 0, "stop", "AM peak"): 1},
        route_names=display["routes"], stop_names=display["stops"],
    )
    assert rows == [expected[0].as_row()]
