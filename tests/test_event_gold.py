from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone

from aklbus.adapters.event_gold import calculate_event_window
from aklbus.core.contracts import ObservedArrival


def test_event_gold_uses_static_eligibility_and_half_open_window(tmp_path) -> None:
    start = int(datetime(2026, 11, 21, 18, tzinfo=timezone.utc).timestamp())
    service_day = "20261122"
    name = f"eligible-{service_day}.jsonl"
    scheduled = {
        "trip_id": "trip-1", "trip_start_date": service_day,
        "stop_sequence": 1, "route_id": "70", "direction_id": 0,
        "stop_id": "stop", "time_period": "AM peak",
        "scheduled_arrival_time": start + 30,
    }
    with zipfile.ZipFile(tmp_path / f"eligible-{service_day}.zip", "w") as archive:
        archive.writestr(name, json.dumps(scheduled) + "\n")
    arrival = ObservedArrival(
        trip_id="trip-1", trip_start_date=service_day, route_id="70",
        direction_id=0, stop_id="stop", stop_sequence=1,
        actual_arrival_time=start + 40, arrival_delay=10,
        scheduled_arrival_time=start + 30,
        source="trip_update_time_elapsed", confidence="high",
        confirmed_at=start + 45, gtfs_version="test",
    )
    display = {"gtfs_version": "test", "routes": {"70": "70"},
               "stops": {"stop": "Example"}}
    rows, eligible = calculate_event_window(
        [arrival], [], tmp_path, display, start, start + 3600,
    )
    assert eligible == 1
    assert len(rows) == 1
    assert rows[0]["eligible_count"] == 1
    assert rows[0]["observed_count"] == 1
    next_rows, _ = calculate_event_window(
        [arrival], [], tmp_path, display, start + 3600, start + 7200,
    )
    assert next_rows == []
