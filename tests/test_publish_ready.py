from __future__ import annotations

import json

import pytest

from pipelines.publish_ready import public_rows, write_atomic, write_manifest


def test_public_rows_mask_insufficient_metrics_and_keep_evidence() -> None:
    rows = public_rows(
        [
            {
                "route_id": "70",
                "coverage": 0.2,
                "observed_count": 1,
                "eligible_count": 5,
                "median_delay_seconds": -200,
                "p90_delay_seconds": -100,
                "median_headway_seconds": 300,
                "p90_headway_seconds": 500,
            }
        ]
    )

    assert rows[0]["coverage"] == 0.2
    assert rows[0]["observed_count"] == 1
    assert rows[0]["eligible_count"] == 5
    assert rows[0]["data_status"] == "insufficient observed data"
    assert rows[0]["median_delay_seconds"] is None
    assert rows[0]["median_headway_seconds"] is None


def test_write_atomic_replaces_previous_complete_document(tmp_path) -> None:
    destination = tmp_path / "exports" / "metrics.json"
    destination.parent.mkdir()
    destination.write_text('[{"old":true}]', encoding="utf-8")

    write_atomic([{"route_id": "70", "coverage": 1.0}], destination)

    assert json.loads(destination.read_text(encoding="utf-8")) == [
        {"route_id": "70", "coverage": 1.0}
    ]
    assert not (destination.parent / ".metrics.json.tmp").exists()


def test_streaming_export_failure_preserves_last_complete_document(tmp_path) -> None:
    destination = tmp_path / "metrics.json"
    destination.write_text('[{"old":true}]', encoding="utf-8")

    def broken_rows():  # noqa: ANN202
        yield {"route_id": "70"}
        raise RuntimeError("incomplete export")

    with pytest.raises(RuntimeError, match="incomplete"):
        write_atomic(broken_rows(), destination)
    assert json.loads(destination.read_text(encoding="utf-8")) == [{"old": True}]
    assert not (tmp_path / ".metrics.json.tmp").exists()


def test_manifest_matches_completed_export(tmp_path) -> None:
    export = tmp_path / "metrics.json"
    manifest_path = tmp_path / "metrics.manifest.json"
    write_atomic([{"route_id": "70"}], export)
    manifest = write_manifest(export, manifest_path)
    assert manifest == json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["bytes"] == export.stat().st_size
