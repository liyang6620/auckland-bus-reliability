from __future__ import annotations

from datetime import datetime, timezone

from aklbus.adapters.window_store import window_bounds


def test_fixed_and_rolling_seven_day_bounds() -> None:
    fixed_start, fixed_end = window_bounds("fixed", "2026112710")
    assert fixed_start == int(datetime(2026, 11, 20, 10, 12, tzinfo=timezone.utc).timestamp())
    assert fixed_end == int(datetime(2026, 11, 27, 10, 12, tzinfo=timezone.utc).timestamp())
    assert fixed_end - fixed_start == 7 * 86400
    rolling_start, rolling_end = window_bounds("rolling", "2026112710")
    assert rolling_end == int(datetime(2026, 11, 27, 11, tzinfo=timezone.utc).timestamp())
    assert rolling_end - rolling_start == 7 * 86400
