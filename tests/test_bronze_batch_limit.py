"""The scheduled bronze run must not select more than six hourly archives."""

from pathlib import Path

import pytest

from pipelines.bronze_available_now import (
    archive_key,
    clean_staged,
    needs_fallback_scan,
    pending_archive_count,
    stage_archives,
)


def test_stage_archives_limits_oldest_and_keeps_remainder(tmp_path: Path) -> None:
    source = tmp_path / "raw"
    queue = source / "bronze_queue"
    for hour in range(14):
        path = source / "hourly" / "2026" / "11" / "23" / f"{hour:02d}.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"archive")

    assert pending_archive_count(source) == 14
    assert stage_archives(source, queue, 6) == 6
    assert pending_archive_count(source) == 14
    assert len(list(queue.rglob("*.zip"))) == 6
    assert len(list((source / "hourly").rglob("*.zip"))) == 8
    assert stage_archives(source, queue, 6) == 6  # a retry does not widen the batch
    assert clean_staged(queue) == 6
    assert pending_archive_count(source) == 8
    assert stage_archives(source, queue, 6) == 6


def test_stage_archives_rejects_nonpositive_limit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="positive"):
        stage_archives(tmp_path / "raw", tmp_path / "raw" / "bronze_queue", 0)


def test_archive_registry_uses_hour_key_and_rechecks_only_uncertain_history() -> None:
    historical = "hourly/2026/11/23/09.zip"
    old_path = "/Volumes/x/raw/hourly/2026/11/23/09.zip"
    queued_path = "/Volumes/x/raw/bronze_queue/hourly/2026/11/23/09.zip"
    assert archive_key(old_path) == archive_key(queued_path) == historical
    assert needs_fallback_scan(None, historical, historical)
    assert not needs_fallback_scan(None, "hourly/2026/11/23/10.zip", historical)
    assert needs_fallback_scan("PENDING", "hourly/2026/11/23/10.zip", historical)
    assert not needs_fallback_scan("COMMITTED", historical, historical)
    with pytest.raises(ValueError, match="status"):
        needs_fallback_scan("UNKNOWN", historical, historical)
