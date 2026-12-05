"""Reduce one raw hour to observed events, then publish the latest gold export."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3

from aklbus.adapters.hourly_events import build_hour, state_after_hour, tracker_from_state

_s3 = boto3.client("s3")
_ssm = boto3.client("ssm")
_HOUR_PATTERN = re.compile(r"^raw/year=(\d{4})/month=(\d{2})/day=(\d{2})/hour=(\d{2})/")
_SEED_PATTERN = re.compile(r"^seed-at:(\d{10})$")
_CURSOR_PATTERN = re.compile(r"^\d{10}$")
_DEFAULT_VOLUME_LIMIT_BYTES = 750 * 1024 * 1024
_MIN_PUBLISH_COVERAGE = 0.5
_MIN_PUBLISH_OBSERVATIONS = 2
_MASKED_FIELDS = (
    "median_delay_seconds",
    "p90_delay_seconds",
    "median_headway_seconds",
    "p90_headway_seconds",
)


def _parameter(name: str) -> str:
    return _ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]


def _oauth_token() -> str:
    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    client_id = _parameter(os.environ["DATABRICKS_CLIENT_ID_PARAMETER"])
    client_secret = _parameter(os.environ["DATABRICKS_CLIENT_SECRET_PARAMETER"])
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": "all-apis"})
    credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    request = urllib.request.Request(
        f"{host}/oidc/v1/token",
        data=body.encode(),
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["access_token"]


def _volume_request(
    host: str,
    token: str,
    path: str,
    *,
    data: bytes | None = None,
    method: str = "GET",
) -> bytes:
    destination = urllib.parse.quote("/" + path.strip("/"), safe="/")
    request = urllib.request.Request(
        f"{host}/api/2.0/fs/files{destination}",
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "User-Agent": "akl-bus-reliability/0.1",
        },
        method=method,
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read()


def _volume_directory(host: str, token: str, path: str) -> list[dict[str, object]]:
    """List one UC Volume directory without exposing paths or credentials in logs."""
    destination = urllib.parse.quote(path.strip("/"), safe="")
    request = urllib.request.Request(
        f"{host}/api/2.0/fs/directories/{destination}",
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": "akl-bus-reliability/0.1",
        },
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.load(response).get("contents", [])


def _volume_usage_bytes(host: str, token: str, root: str) -> int:
    pending = ["/" + root.strip("/") + "/raw",
               "/" + root.strip("/") + "/events"]
    total = 0
    while pending:
        path = pending.pop()
        try:
            contents = _volume_directory(host, token, path)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            continue
        for item in contents:
            if item.get("is_directory"):
                pending.append(str(item["path"]))
            else:
                total += int(item.get("file_size") or 0)
    return total


def _completed_hours(bucket: str, cursor: str) -> list[tuple[str, list[str]]]:
    current_hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    seeded = _SEED_PATTERN.fullmatch(cursor)
    if cursor.startswith("seed-at:") and seeded is None:
        raise ValueError("invalid event cursor cutover hour")
    if cursor != "not-started" and seeded is None and not _CURSOR_PATTERN.fullmatch(cursor):
        raise ValueError("invalid event cursor hour")
    start_hour = None
    if seeded is not None:
        start_hour = seeded.group(1)
    elif cursor != "not-started":
        start_hour = (datetime.strptime(cursor, "%Y%m%d%H") + timedelta(hours=1)).strftime(
            "%Y%m%d%H"
        )
    listing = {"Bucket": bucket, "Prefix": "raw/"}
    if start_hour is not None:
        listing["StartAfter"] = (
            f"raw/year={start_hour[:4]}/month={start_hour[4:6]}/"
            f"day={start_hour[6:8]}/hour={start_hour[8:10]}/"
        )
    grouped: dict[str, list[str]] = {}
    pages = _s3.get_paginator("list_objects_v2").paginate(**listing)
    for page in pages:
        for item in page.get("Contents", []):
            key = item["Key"]
            match = _HOUR_PATTERN.match(key)
            if not match:
                continue
            hour = "".join(match.groups())
            if hour < current_hour and (
                cursor == "not-started" or (seeded is not None and hour >= seeded.group(1))
                or (seeded is None and hour > cursor)
            ):
                grouped.setdefault(hour, []).append(key)
    return [(hour, sorted(grouped[hour])) for hour in sorted(grouped)]


def _next_completed_hour(bucket: str, cursor: str) -> tuple[str, list[str]] | None:
    hours = _completed_hours(bucket, cursor)
    return hours[0] if hours else None


def _metadata() -> tuple[dict[str, tuple[str, int]], str]:
    config_root = Path(os.environ.get("GTFS_CONFIG_DIR", "/var/task/config"))
    raw = json.loads((config_root / "trip_metadata.json").read_text(encoding="utf-8"))
    display = json.loads((config_root / "display_names.json").read_text(encoding="utf-8"))
    metadata = {
        trip_id: (str(value["route_id"]), int(value["direction_id"]))
        for trip_id, value in raw.items()
    }
    return metadata, str(display["gtfs_version"])


def _snapshot_payloads(bucket: str, keys: list[str]):  # noqa: ANN201
    """Read one compressed S3 object at a time and release it before the next."""
    for key in keys:
        response = _s3.get_object(Bucket=bucket, Key=key)
        metadata = response.get("Metadata", {})
        compressed = response["Body"].read()
        captured = metadata.get("captured-at")
        captured_epoch = (
            int(datetime.fromisoformat(captured).timestamp()) if captured else None
        )
        yield gzip.decompress(compressed), captured_epoch


def _push_hour(
    token: str, *, selection: tuple[str, list[str]] | None = None,
    cursor: str | None = None,
) -> dict[str, object]:
    bucket = os.environ["RAW_BUCKET"]
    cursor_name = os.environ["PUBLISH_CURSOR_PARAMETER"]
    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    root = os.environ["DATABRICKS_VOLUME_PATH"].strip("/")
    volume_bytes = _volume_usage_bytes(host, token, root)
    volume_limit = int(
        os.environ.get("DATABRICKS_VOLUME_LIMIT_BYTES", _DEFAULT_VOLUME_LIMIT_BYTES)
    )
    if volume_bytes >= volume_limit:
        return {
            "uploaded": False,
            "snapshot_count": 0,
            "deferred": "volume_capacity_guard",
            "volume_bytes": volume_bytes,
        }
    cursor = _parameter(cursor_name) if cursor is None else cursor
    if cursor == "CUTOVER_REQUIRED":
        return {"uploaded": False, "snapshot_count": 0,
                "deferred": "event_cursor_cutover_required"}
    selection = selection if selection is not None else _next_completed_hour(bucket, cursor)
    if selection is None:
        return {"uploaded": False, "snapshot_count": 0}
    hour, keys = selection
    trip_metadata, gtfs_version = _metadata()
    prior_state = None
    if cursor != "not-started" and not _SEED_PATTERN.fullmatch(cursor):
        prior_state = _s3.get_object(
            Bucket=bucket, Key=f"state/hourly/{cursor}.json.gz"
        )["Body"].read()
    tracker = tracker_from_state(prior_state, gtfs_version)
    final_path = (
        f"{root}/events/hourly/{hour[:4]}/{hour[4:6]}/{hour[6:8]}/{hour[8:10]}.jsonl.gz"
    )
    temporary_path = final_path + ".tmp"
    with tempfile.TemporaryDirectory() as scratch:
        event_path = Path(scratch) / "events.jsonl.gz"
        summary = build_hour(
            hour, _snapshot_payloads(bucket, keys), tracker=tracker,
            trip_metadata=trip_metadata, destination=event_path,
        )
        document = event_path.read_bytes()
        digest = hashlib.sha256(document).hexdigest()
        try:
            existing = _volume_request(host, token, final_path)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            existing = None
        if existing is not None:
            if hashlib.sha256(existing).hexdigest() != digest:
                raise RuntimeError("existing hourly event file conflicts with deterministic output")
        else:
            _volume_request(host, token, temporary_path, data=document, method="PUT")
            if hashlib.sha256(_volume_request(host, token, temporary_path)).hexdigest() != digest:
                raise RuntimeError("temporary hourly upload failed SHA-256 verification")
            _volume_request(host, token, final_path, data=document, method="PUT")
            if hashlib.sha256(_volume_request(host, token, final_path)).hexdigest() != digest:
                raise RuntimeError("final hourly upload failed SHA-256 verification")
            try:
                _volume_request(host, token, temporary_path, method="DELETE")
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
        _s3.put_object(
            Bucket=bucket, Key=f"state/hourly/{hour}.json.gz",
            Body=state_after_hour(tracker, hour), ContentType="application/json",
            ContentEncoding="gzip", ServerSideEncryption="AES256",
        )
    _ssm.put_parameter(Name=cursor_name, Value=hour, Type="String", Overwrite=True)
    return {"uploaded": existing is None, "source_hour": hour,
            "snapshot_count": summary.snapshot_count,
            "source_update_count": summary.update_count,
            "observed_count": summary.observed_count,
            "eligible_count": summary.eligible_count,
            "event_bytes": summary.event_bytes}


def _push_pending_hours(token: str, context: object) -> dict[str, object]:
    """Drain completed hours while reserving a full slow-hour and upload margin."""
    cursor = _parameter(os.environ["PUBLISH_CURSOR_PARAMETER"])
    if cursor == "CUTOVER_REQUIRED":
        return {"hours_processed": 0, "deferred": "event_cursor_cutover_required"}
    pending = _completed_hours(os.environ["RAW_BUCKET"], cursor)
    if not pending:
        return {"hours_processed": 0, "remaining_hours": 0}
    remaining_ms = getattr(context, "get_remaining_time_in_millis", None)
    if not callable(remaining_ms):
        raise RuntimeError("Lambda remaining-time context is required for backlog processing")
    processed = []
    longest_seconds = 0.0
    for selection in pending:
        # Reserve the slowest observed hour plus upload/publish overhead. The
        # first hour uses 150 seconds until an actual duration is available.
        reserve_seconds = max(150.0, longest_seconds + 60.0)
        if remaining_ms() / 1000 <= reserve_seconds:
            break
        started = time.monotonic()
        result = _push_hour(token, selection=selection, cursor=cursor)
        longest_seconds = max(longest_seconds, time.monotonic() - started)
        if "deferred" in result:
            return {"hours_processed": len(processed), "remaining_hours":
                    len(pending) - len(processed), "deferred": result["deferred"],
                    "hour_results": processed}
        cursor = str(result["source_hour"])
        hour_result = {
            "source_hour": cursor, "elapsed_seconds": round(time.monotonic() - started, 3),
            "snapshot_count": result["snapshot_count"],
            "event_bytes": result["event_bytes"],
            "uploaded": result["uploaded"],
        }
        print(json.dumps({"event": "source_hour_committed", **hour_result}))
        processed.append(hour_result)
    return {"hours_processed": len(processed),
            "remaining_hours": len(pending) - len(processed),
            "hour_results": processed}


def _publish_gold(token: str) -> bool:
    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    root = os.environ["DATABRICKS_VOLUME_PATH"].strip("/")
    try:
        manifest = json.loads(_volume_request(
            host, token, f"{root}/exports/metrics.manifest.json"
        ))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    version = manifest.get("version")
    if not isinstance(version, str) or re.fullmatch(r"[a-f0-9]{64}", version) is None:
        raise ValueError("invalid gold export manifest version")
    state_key = "state/hourly/published-metrics.json"
    bucket = os.environ["RAW_BUCKET"]
    try:
        previous = json.loads(_s3.get_object(Bucket=bucket, Key=state_key)["Body"].read())
    except Exception as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code")
        if code not in ("NoSuchKey", "404"):
            raise
        previous = {}
    if previous.get("version") == version:
        return False
    document = _volume_request(host, token, f"{root}/exports/metrics.json")
    if hashlib.sha256(document).hexdigest() != version or len(document) != manifest.get("bytes"):
        raise ValueError("gold export does not match completed manifest")
    rows = json.loads(document)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("gold export must be a JSON array of objects")
    for row in rows:
        coverage = float(row.get("coverage") or 0)
        observed = int(row.get("observed_count") or 0)
        insufficient = coverage < _MIN_PUBLISH_COVERAGE or observed < _MIN_PUBLISH_OBSERVATIONS
        expected_status = "insufficient observed data" if insufficient else "observed data"
        if row.get("data_status") != expected_status:
            raise ValueError("gold export data status does not match its evidence")
        if insufficient and any(row.get(field) is not None for field in _MASKED_FIELDS):
            raise ValueError("gold export exposes metrics for insufficient observed data")
    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    # S3 PUT is the final action. Any Files API, parse, or validation failure above
    # leaves the previously published object untouched; S3 replaces atomically.
    _s3.put_object(
        Bucket=os.environ["SITE_BUCKET"],
        Key="data/metrics.json",
        Body=gzip.compress(canonical, compresslevel=6, mtime=0),
        ContentType="application/json",
        ContentEncoding="gzip",
        CacheControl="max-age=60",
        ServerSideEncryption="AES256",
    )
    _s3.put_object(
        Bucket=bucket, Key=state_key,
        Body=json.dumps({"version": version}).encode(),
        ContentType="application/json", ServerSideEncryption="AES256",
    )
    return True


def handler(event: object, context: object) -> dict[str, object]:
    del event
    started = time.monotonic()
    token = _oauth_token()
    result = {
        "event": "publish_complete",
        **_push_pending_hours(token, context),
        "gold_published": _publish_gold(token),
        "elapsed_ms": round((time.monotonic() - started) * 1000),
    }
    print(json.dumps(result))
    return result
