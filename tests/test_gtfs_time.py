from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from scripts.prepare_real_local_config import gtfs_seconds, scheduled_epoch


def test_gtfs_time_over_24_hours_stays_on_service_day_timeline() -> None:
    service_day = date(2026, 11, 15)
    actual = datetime.fromtimestamp(
        scheduled_epoch(service_day, "25:15:30"), ZoneInfo("Pacific/Auckland")
    )
    assert actual.isoformat() == "2026-11-16T01:15:30+13:00"
    assert gtfs_seconds("25:15:30") == 90930


@pytest.mark.parametrize("value", ["23:60:00", "24:00:60", "-1:00:00"])
def test_invalid_gtfs_time_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="invalid GTFS time"):
        gtfs_seconds(value)
