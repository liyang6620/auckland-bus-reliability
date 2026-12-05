#!/usr/bin/env python3
"""Upload a verified local fixed-window export to the Project B UC Volume."""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.parse
import urllib.request
from pathlib import Path

from scripts.verify_stage2_events import env_values

VOLUME = "/Volumes/workspace/akl_bus_landing/realtime/exports"
EXPECTED_GROUPS = 47_728
EXPECTED_GOLD_SHA256 = "7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e"


def request(host: str, token: str, name: str, *, content: bytes | None = None) -> bytes:
    destination = urllib.parse.quote(f"{VOLUME}/{name}", safe="/")
    endpoint = f"{host.rstrip('/')}/api/2.0/fs/files{destination}"
    method = "PUT" if content is not None else "GET"
    call = urllib.request.Request(
        endpoint, data=content, method=method,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(call, timeout=60) as response:
        return response.read()


def upload(export_dir: Path) -> dict[str, object]:
    resolved = export_dir.resolve()
    if not str(resolved).upper().startswith("D:\\"):
        raise ValueError("export must be on D drive")
    result = json.loads((resolved / "result.json").read_text(encoding="utf-8"))
    if result["gold_groups"] != EXPECTED_GROUPS or result["gold_sha256"] != EXPECTED_GOLD_SHA256:
        raise ValueError("fixed-window gold result differs from approved baseline")
    metrics = (resolved / "metrics.json").read_bytes()
    manifest = (resolved / "metrics.manifest.json").read_bytes()
    marker = json.loads(manifest)
    if marker != {"version": hashlib.sha256(metrics).hexdigest(), "bytes": len(metrics)}:
        raise ValueError("local export and manifest differ")
    rows = json.loads(metrics)
    if len(rows) != EXPECTED_GROUPS:
        raise ValueError("public export group count differs from approved baseline")
    masked = 0
    for row in rows:
        insufficient = row["coverage"] < 0.5 or row["observed_count"] < 2
        if insufficient:
            masked += 1
            if row["data_status"] != "insufficient observed data" or any(
                row[key] is not None for key in (
                    "median_delay_seconds", "p90_delay_seconds",
                    "median_headway_seconds", "p90_headway_seconds",
                )
            ):
                raise ValueError("insufficient group contains a visible metric")

    environment = env_values()
    host = environment["DATABRICKS_HOST"]
    token = environment["DATABRICKS_TOKEN"]
    # The manifest is committed last, so a reader cannot accept a partial new export.
    request(host, token, "metrics.json", content=metrics)
    remote_digest = hashlib.sha256(request(host, token, "metrics.json")).digest()
    if remote_digest != hashlib.sha256(metrics).digest():
        raise RuntimeError("remote metrics digest mismatch")
    request(host, token, "metrics.manifest.json", content=manifest)
    if request(host, token, "metrics.manifest.json") != manifest:
        raise RuntimeError("remote manifest mismatch")
    return {"gold_groups": len(rows), "masked_groups": masked,
            "export_bytes": len(metrics), "remote_verified": True}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(upload(args.export_dir), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
