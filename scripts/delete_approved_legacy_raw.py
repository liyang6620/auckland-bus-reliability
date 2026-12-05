#!/usr/bin/env python3
"""Delete only the 22 PM-approved legacy Volume archives after exact inventory check."""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from scripts.verify_stage2_events import VOLUME, env_values, fetch

APPROVALS = Path(__file__).resolve().parents[1] / "docs/measurement-week-approvals.md"
RAW = VOLUME + "/raw"
ROW = re.compile(r"^\|\s*\d+\s*\| `(?P<path>hourly/[^`]+\.zip)` \| (?P<size>[\d,]+) \|$")


def approved_inventory() -> dict[str, int]:
    rows = {}
    for line in APPROVALS.read_text(encoding="utf-8").splitlines():
        match = ROW.fullmatch(line)
        if match:
            path = match.group("path")
            if path in rows:
                raise ValueError("duplicate approved path")
            rows[path] = int(match.group("size").replace(",", ""))
    expected = {
        *(f"hourly/2026/11/26/{hour:02d}.zip" for hour in range(11, 24)),
        *(f"hourly/2026/11/27/{hour:02d}.zip" for hour in range(0, 9)),
    }
    if set(rows) != expected or len(rows) != 22 or sum(rows.values()) != 454_730_566:
        raise ValueError("approval manifest has changed or its total does not match")
    return rows


def current_inventory(host: str, token: str) -> dict[str, int]:
    pending = [RAW]
    found: dict[str, int] = {}
    while pending:
        path = pending.pop()
        listing = json.loads(fetch(host, token, path, directory=True))
        for item in listing.get("contents", []):
            if item.get("is_directory"):
                pending.append(str(item["path"]))
            else:
                relative = str(item["path"]).removeprefix(RAW + "/")
                if relative in found or relative.startswith("/"):
                    raise ValueError("unexpected or duplicate Volume path")
                found[relative] = int(item.get("file_size") or 0)
    return found


def delete(host: str, token: str, relative: str) -> None:
    destination = urllib.parse.quote(f"{RAW}/{relative}", safe="/")
    request = urllib.request.Request(
        host + "/api/2.0/fs/files" + destination,
        method="DELETE",
        headers={"Authorization": "Bearer " + token},
    )
    with urllib.request.urlopen(request, timeout=45):
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    environment = env_values()
    host = environment["DATABRICKS_HOST"].rstrip("/")
    token = environment["DATABRICKS_TOKEN"]
    expected = approved_inventory()
    before = current_inventory(host, token)
    if before != expected:
        raise RuntimeError("Volume raw inventory differs from PM-approved paths or sizes")
    if not args.execute:
        print(json.dumps({"verified": True, "count": len(before),
                          "bytes": sum(before.values()), "deleted": 0}))
        return 0
    deleted = 0
    for relative in sorted(expected):
        delete(host, token, relative)
        deleted += 1
    after = current_inventory(host, token)
    if after:
        raise RuntimeError("post-delete raw inventory is not empty")
    print(json.dumps({"verified_before": True, "deleted": deleted,
                      "deleted_bytes": sum(before.values()), "raw_files_after": len(after)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
