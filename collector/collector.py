"""AWS Lambda raw collector: fetch one protobuf snapshot and store it gzipped."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import boto3

_ssm = boto3.client("ssm")
_s3 = boto3.client("s3")
_api_key: str | None = None
_RETRIABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
_REQUEST_TIMEOUT_SECONDS = 6


def _key() -> str:
    global _api_key
    if _api_key is None:
        _api_key = _ssm.get_parameter(
            Name=os.environ["AT_API_KEY_PARAMETER"], WithDecryption=True
        )["Parameter"]["Value"]
    return _api_key


def _can_retry(context: object) -> bool:
    remaining = getattr(context, "get_remaining_time_in_millis", None)
    return remaining is None or remaining() >= 8_000


def _fetch(request: urllib.request.Request, context: object) -> tuple[bytes, int]:
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=_REQUEST_TIMEOUT_SECONDS) as response:
                payload = response.read()
                if response.headers.get("Content-Encoding", "identity").lower() == "gzip":
                    payload = gzip.decompress(payload)
                return payload, response.status
        except urllib.error.HTTPError as exc:
            retry = attempt == 0 and exc.code in _RETRIABLE_HTTP_STATUSES and _can_retry(context)
            if not retry:
                print(json.dumps({"event": "collect_failed", "status": exc.code}))
                raise
        except (urllib.error.URLError, TimeoutError) as exc:
            retry = attempt == 0 and _can_retry(context)
            if not retry:
                print(json.dumps({"event": "collect_failed", "error": type(exc).__name__}))
                raise
        time.sleep(0.75 * (2**attempt))
    raise RuntimeError("unreachable collector retry state")


def handler(event: object, context: object) -> dict[str, object]:
    del event
    started = time.monotonic()
    request = urllib.request.Request(
        os.environ.get("AT_REALTIME_URL", "https://api.at.govt.nz/realtime/legacy/"),
        headers={
            "Ocp-Apim-Subscription-Key": _key(),
            "Accept": "application/x-protobuf",
            "Accept-Encoding": "gzip",
            "User-Agent": "akl-bus-reliability/0.1",
        },
    )
    payload, source_status = _fetch(request, context)
    compressed = gzip.compress(payload, compresslevel=6, mtime=0)

    now = datetime.now(timezone.utc)
    request_id = getattr(context, "aws_request_id", "local")
    object_key = now.strftime("raw/year=%Y/month=%m/day=%d/hour=%H/") + (
        f"{now.strftime('%Y%m%dT%H%M%S.%fZ')}-{request_id}.pb.gz"
    )
    _s3.put_object(
        Bucket=os.environ["RAW_BUCKET"],
        Key=object_key,
        Body=compressed,
        ContentType="application/x-protobuf",
        ContentEncoding="gzip",
        Metadata={
            "captured-at": now.isoformat(),
            "source-status": str(source_status),
            "original-bytes": str(len(payload)),
            "original-sha256": hashlib.sha256(payload).hexdigest(),
        },
        ServerSideEncryption="AES256",
    )
    elapsed_ms = round((time.monotonic() - started) * 1000)
    print(
        json.dumps(
            {
                "event": "snapshot_stored",
                "compressed_bytes": len(compressed),
                "elapsed_ms": elapsed_ms,
            }
        )
    )
    return {"ok": True, "compressed_bytes": len(compressed), "elapsed_ms": elapsed_ms}
