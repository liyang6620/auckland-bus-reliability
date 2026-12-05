"""Watched local collector. This module must never be used as an unattended service."""

from __future__ import annotations

import gzip
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from apscheduler.schedulers.background import BackgroundScheduler

ENDPOINT = "https://api.at.govt.nz/realtime/legacy/"


def collect_once() -> Path:
    key = os.environ.get("AT_API_KEY")
    if not key:
        raise RuntimeError("AT_API_KEY is required")
    data_root = Path(os.environ.get("AKLBUS_DATA_ROOT", "/data"))
    now = datetime.now(timezone.utc)
    destination = data_root / "raw" / now.strftime("%Y/%m/%d/%H")
    destination.mkdir(parents=True, exist_ok=True)
    response = requests.get(
        ENDPOINT,
        headers={
            "Accept": "application/x-protobuf",
            "Ocp-Apim-Subscription-Key": key,
            "User-Agent": "akl-bus-reliability/0.1 local-watched",
        },
        timeout=16,
    )
    response.raise_for_status()
    target = destination / f"{now.strftime('%Y%m%dT%H%M%S.%fZ')}.pb.gz"
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_bytes(gzip.compress(response.content, compresslevel=6, mtime=0))
    temporary.replace(target)
    print(
        f"captured status={response.status_code} bytes={len(response.content)} path={target.name}"
    )
    return target


def main() -> int:
    if os.environ.get("AKLBUS_ENV") != "local":
        raise RuntimeError("local collector requires AKLBUS_ENV=local")
    if os.environ.get("AKLBUS_WATCHED") != "1":
        raise RuntimeError("set AKLBUS_WATCHED=1 only while an owner is actively watching")
    minutes = int(os.environ.get("AKLBUS_RUN_MINUTES", "60"))
    if not 1 <= minutes <= 120:
        raise RuntimeError("AKLBUS_RUN_MINUTES must be between 1 and 120")
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(collect_once, "interval", seconds=60, max_instances=1, coalesce=True)
    collect_once()
    scheduler.start()
    deadline = time.monotonic() + minutes * 60
    try:
        while time.monotonic() < deadline:
            time.sleep(min(1, deadline - time.monotonic()))
    finally:
        scheduler.shutdown(wait=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
