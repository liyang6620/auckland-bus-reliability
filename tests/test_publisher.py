from __future__ import annotations

import gzip
import hashlib
import importlib
import io
import json
import sys
import types
import urllib.error
from unittest.mock import Mock

import pytest


def load_publisher(monkeypatch):  # noqa: ANN001
    s3 = Mock()
    ssm = Mock()
    boto3 = types.SimpleNamespace(client=lambda name: s3 if name == "s3" else ssm)
    monkeypatch.setitem(sys.modules, "boto3", boto3)
    sys.modules.pop("publisher.publisher", None)
    module = importlib.import_module("publisher.publisher")
    return module, s3


def test_publisher_reads_export_only_through_files_api(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setenv("SITE_BUCKET", "site")
    monkeypatch.setenv("RAW_BUCKET", "raw")
    rows = [
        {
            "route_id": "70",
            "coverage": 0.8,
            "observed_count": 8,
            "data_status": "observed data",
            "median_delay_seconds": 20,
        }
    ]
    document = json.dumps(rows).encode()
    version = hashlib.sha256(document).hexdigest()
    manifest = json.dumps({"version": version, "bytes": len(document)}).encode()
    volume_request = Mock(side_effect=[manifest, document])
    monkeypatch.setattr(publisher, "_volume_request", volume_request)

    class Missing(Exception):
        response = {"Error": {"Code": "NoSuchKey"}}

    s3.get_object.side_effect = Missing()

    assert publisher._publish_gold("token") is True
    assert volume_request.call_count == 2
    volume_request.assert_any_call(
        "https://example.invalid",
        "token",
        "Volumes/workspace/project/realtime/exports/metrics.json",
    )
    site_put = s3.put_object.call_args_list[0].kwargs
    assert json.loads(gzip.decompress(site_put["Body"])) == rows
    assert site_put["ContentEncoding"] == "gzip"
    assert s3.put_object.call_count == 2


def test_failed_export_does_not_replace_previous_site_object(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setenv("SITE_BUCKET", "site")

    def fail(*args, **kwargs):  # noqa: ANN002, ANN003
        raise urllib.error.URLError("simulated export failure")

    monkeypatch.setattr(publisher, "_volume_request", fail)

    with pytest.raises(urllib.error.URLError):
        publisher._publish_gold("token")
    s3.put_object.assert_not_called()


def test_unchanged_manifest_skips_large_files_api_read(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setenv("RAW_BUCKET", "raw")
    version = "a" * 64
    manifest = json.dumps({"version": version, "bytes": 123}).encode()
    request = Mock(return_value=manifest)
    monkeypatch.setattr(publisher, "_volume_request", request)
    s3.get_object.return_value = {"Body": io.BytesIO(json.dumps({"version": version}).encode())}
    assert publisher._publish_gold("token") is False
    assert request.call_count == 1
    s3.put_object.assert_not_called()


def test_missing_manifest_preserves_current_site(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    missing = urllib.error.HTTPError("manifest", 404, "missing", {}, None)
    monkeypatch.setattr(publisher, "_volume_request", Mock(side_effect=missing))
    assert publisher._publish_gold("token") is False
    s3.put_object.assert_not_called()


def test_manifest_mismatch_does_not_replace_site(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setenv("RAW_BUCKET", "raw")
    version = "a" * 64
    manifest = json.dumps({"version": version, "bytes": 2}).encode()
    monkeypatch.setattr(publisher, "_volume_request", Mock(side_effect=[manifest, b"{}"]))
    s3.get_object.return_value = {"Body": io.BytesIO(b"{}")}
    with pytest.raises(ValueError, match="does not match"):
        publisher._publish_gold("token")
    s3.put_object.assert_not_called()


def test_volume_capacity_guard_defers_upload_without_advancing_cursor(monkeypatch) -> None:
    publisher, _ = load_publisher(monkeypatch)
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setenv("DATABRICKS_VOLUME_LIMIT_BYTES", "100")
    monkeypatch.setattr(publisher, "_volume_usage_bytes", lambda *args: 100)
    publisher._ssm.put_parameter.reset_mock()

    result = publisher._push_hour("token")

    assert result["uploaded"] is False
    assert result["deferred"] == "volume_capacity_guard"
    assert result["volume_bytes"] == 100
    publisher._ssm.put_parameter.assert_not_called()


def test_hourly_events_checkpoint_advances_only_after_verified_upload(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setattr(publisher, "_volume_usage_bytes", lambda *args: 0)
    monkeypatch.setattr(publisher, "_next_completed_hour", lambda *args: ("2026112118", ["key"]))
    monkeypatch.setattr(publisher, "_parameter", lambda *args: "not-started")
    monkeypatch.setattr(publisher, "_metadata", lambda: ({"trip": ("70", 0)}, "v1"))
    monkeypatch.setattr(publisher, "_snapshot_payloads", lambda *args: iter(()))
    monkeypatch.setattr(publisher, "tracker_from_state", lambda *args: Mock())
    monkeypatch.setattr(publisher, "state_after_hour", lambda *args: b"checkpoint")

    def build(hour, snapshots, *, tracker, trip_metadata, destination):  # noqa: ANN001
        del hour, snapshots, tracker, trip_metadata
        destination.write_bytes(b"event-file")
        return types.SimpleNamespace(snapshot_count=1, update_count=10,
                                     observed_count=2, eligible_count=3, event_bytes=10)

    monkeypatch.setattr(publisher, "build_hour", build)
    files: dict[str, bytes] = {}

    def volume(host, token, path, *, data=None, method="GET"):  # noqa: ANN001
        del host, token
        if method == "PUT":
            files[path] = data
            return b""
        if method == "DELETE":
            files.pop(path)
            return b""
        if path not in files:
            raise urllib.error.HTTPError(path, 404, "missing", {}, None)
        return files[path]

    monkeypatch.setattr(publisher, "_volume_request", volume)
    result = publisher._push_hour("token")
    assert result["uploaded"] is True
    assert result["event_bytes"] == 10
    assert s3.put_object.call_args.kwargs["Key"] == "state/hourly/2026112118.json.gz"
    assert publisher._ssm.put_parameter.call_args.kwargs["Value"] == "2026112118"


def test_failed_hourly_event_upload_does_not_advance_state_or_cursor(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setattr(publisher, "_volume_usage_bytes", lambda *args: 0)
    monkeypatch.setattr(publisher, "_next_completed_hour", lambda *args: ("2026112118", []))
    monkeypatch.setattr(publisher, "_parameter", lambda *args: "not-started")
    monkeypatch.setattr(publisher, "_metadata", lambda: ({}, "v1"))

    def fail(*args, **kwargs):  # noqa: ANN002, ANN003
        raise RuntimeError("simulated local build failure")

    monkeypatch.setattr(publisher, "build_hour", fail)
    publisher._ssm.put_parameter.reset_mock()
    with pytest.raises(RuntimeError, match="simulated"):
        publisher._push_hour("token")
    s3.put_object.assert_not_called()
    publisher._ssm.put_parameter.assert_not_called()


def test_event_cutover_guard_does_not_select_old_raw_hours(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setattr(publisher, "_volume_usage_bytes", lambda *args: 0)
    monkeypatch.setattr(publisher, "_parameter", lambda *args: "CUTOVER_REQUIRED")
    publisher._ssm.put_parameter.reset_mock()
    result = publisher._push_hour("token")
    assert result["deferred"] == "event_cursor_cutover_required"
    s3.get_object.assert_not_called()
    publisher._ssm.put_parameter.assert_not_called()


def test_thirty_hour_backlog_drains_across_calls_in_hour_order(monkeypatch) -> None:
    publisher, _ = load_publisher(monkeypatch)
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    hours = [f"2026112{day}{hour:02d}" for day in (1, 2) for hour in range(24)][:30]
    cursor = {"value": "not-started"}
    clock = {"now": 0.0}
    committed = []
    state_digest = {"value": b"initial"}

    monkeypatch.setattr(publisher, "_parameter", lambda name: cursor["value"])
    monkeypatch.setattr(
        publisher, "_completed_hours",
        lambda bucket, after: [
            (hour, [hour]) for hour in hours if after == "not-started" or hour > after
        ],
    )
    monkeypatch.setattr(publisher.time, "monotonic", lambda: clock["now"])

    def push(token, *, selection, cursor: str):  # noqa: ANN001
        del token
        hour, keys = selection
        assert keys == [hour]
        assert cursor == "not-started" or hour > cursor
        clock["now"] += 35.0
        committed.append(hour)
        state_digest["value"] = hashlib.sha256(
            state_digest["value"] + hour.encode()
        ).digest()
        # Model the real per-hour upload -> checkpoint -> cursor commit.
        cursor_state["value"] = hour
        return {"source_hour": hour, "snapshot_count": 60, "event_bytes": 100,
                "uploaded": True}

    cursor_state = cursor
    monkeypatch.setattr(publisher, "_push_hour", push)

    class Context:
        def __init__(self) -> None:
            self.started = clock["now"]

        def get_remaining_time_in_millis(self) -> int:
            return int((300 - (clock["now"] - self.started)) * 1000)

    calls = []
    while cursor["value"] != hours[-1]:
        result = publisher._push_pending_hours("token", Context())
        assert result["hours_processed"] > 0
        calls.append(result)
    assert len(calls) > 1
    assert calls[-1]["remaining_hours"] == 0
    assert committed == hours
    assert committed == sorted(committed)
    sequential = b"initial"
    for hour in hours:
        sequential = hashlib.sha256(sequential + hour.encode()).digest()
    assert state_digest["value"] == sequential
    assert publisher._push_pending_hours("token", Context())["hours_processed"] == 0


def test_seed_at_cutover_includes_first_hour_without_prior_checkpoint(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    pages = [{"Contents": [
        {"Key": "raw/year=2026/month=11/day=20/hour=09/early.pb.gz"},
        {"Key": "raw/year=2026/month=11/day=20/hour=10/first.pb.gz"},
        {"Key": "raw/year=2026/month=11/day=20/hour=11/next.pb.gz"},
    ]}]
    paginator = s3.get_paginator.return_value
    paginator.paginate.return_value = pages
    hours = publisher._completed_hours("raw", "seed-at:2026112010")
    assert [hour for hour, _ in hours] == ["2026112010", "2026112011"]
    paginator.paginate.assert_called_with(
        Bucket="raw", Prefix="raw/",
        StartAfter="raw/year=2026/month=11/day=20/hour=10/",
    )
    later = publisher._completed_hours("raw", "2026112010")
    assert [hour for hour, _ in later] == ["2026112011"]
    paginator.paginate.assert_called_with(
        Bucket="raw", Prefix="raw/",
        StartAfter="raw/year=2026/month=11/day=20/hour=11/",
    )
    with pytest.raises(ValueError, match="invalid event cursor"):
        publisher._completed_hours("raw", "seed-at:bad")


def test_completed_hour_listing_crosses_month_boundary(monkeypatch) -> None:
    publisher, s3 = load_publisher(monkeypatch)
    paginator = s3.get_paginator.return_value
    paginator.paginate.return_value = []
    assert publisher._completed_hours("raw", "2026113023") == []
    paginator.paginate.assert_called_once_with(
        Bucket="raw", Prefix="raw/",
        StartAfter="raw/year=2026/month=12/day=01/hour=00/",
    )


def _prepare_retry_hour(monkeypatch):  # noqa: ANN001, ANN202
    publisher, s3 = load_publisher(monkeypatch)
    s3.get_object.return_value = {"Body": io.BytesIO(b"prior-state")}
    monkeypatch.setattr(publisher, "tracker_from_state", lambda *args: Mock())
    monkeypatch.setenv("RAW_BUCKET", "raw")
    monkeypatch.setenv("PUBLISH_CURSOR_PARAMETER", "/cursor")
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.invalid")
    monkeypatch.setenv("DATABRICKS_VOLUME_PATH", "/Volumes/workspace/project/realtime")
    monkeypatch.setattr(publisher, "_volume_usage_bytes", lambda *args: 0)
    monkeypatch.setattr(publisher, "_metadata", lambda: ({}, "v1"))
    monkeypatch.setattr(publisher, "_snapshot_payloads", lambda *args: iter(()))
    monkeypatch.setattr(publisher, "state_after_hour", lambda *args: b"checkpoint")

    def build(hour, snapshots, *, tracker, trip_metadata, destination):  # noqa: ANN001
        del hour, snapshots, tracker, trip_metadata
        destination.write_bytes(b"verified-event")
        return types.SimpleNamespace(snapshot_count=60, update_count=10,
                                     observed_count=2, eligible_count=3, event_bytes=14)

    monkeypatch.setattr(publisher, "build_hour", build)
    return publisher, s3


def test_missing_temporary_cleanup_after_verified_final_still_commits(monkeypatch) -> None:
    publisher, s3 = _prepare_retry_hour(monkeypatch)
    files = {}
    calls = []

    def volume(host, token, path, *, data=None, method="GET"):  # noqa: ANN001
        del host, token
        calls.append((method, path))
        if method == "PUT":
            files[path] = data
            return b""
        if method == "DELETE":
            raise urllib.error.HTTPError(path, 404, "already removed", {}, None)
        if path not in files:
            raise urllib.error.HTTPError(path, 404, "missing", {}, None)
        return files[path]

    monkeypatch.setattr(publisher, "_volume_request", volume)
    result = publisher._push_hour(
        "token", selection=("2026112018", ["key"]), cursor="2026112017"
    )
    assert result["uploaded"] is True
    assert calls[-1][0] == "DELETE"
    assert s3.put_object.call_args.kwargs["Key"] == "state/hourly/2026112018.json.gz"
    assert publisher._ssm.put_parameter.call_args.kwargs["Value"] == "2026112018"


def test_verified_existing_final_without_checkpoint_commits_without_upload(monkeypatch) -> None:
    publisher, s3 = _prepare_retry_hour(monkeypatch)
    methods = []

    def volume(host, token, path, *, data=None, method="GET"):  # noqa: ANN001
        del host, token, path, data
        methods.append(method)
        return b"verified-event"

    monkeypatch.setattr(publisher, "_volume_request", volume)
    result = publisher._push_hour(
        "token", selection=("2026112018", ["key"]), cursor="2026112017"
    )
    assert result["uploaded"] is False
    assert methods == ["GET"]
    assert s3.put_object.call_args.kwargs["Key"] == "state/hourly/2026112018.json.gz"
    assert publisher._ssm.put_parameter.call_args.kwargs["Value"] == "2026112018"
