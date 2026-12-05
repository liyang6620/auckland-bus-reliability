#!/usr/bin/env python3
"""Submit at most one tiny serverless compute probe per Auckland calendar day."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.verify_stage2_events import env_values

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "data/databricks-compute-probe.json"
NOTEBOOK = "/Shared/akl-bus-reliability-compute-probe"
NZ = ZoneInfo("Pacific/Auckland")


def call(host: str, token: str, method: str, endpoint: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        host.rstrip("/") + endpoint, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = response.read()
        return json.loads(payload) if payload else {}


def main() -> int:
    today = datetime.now(NZ).date().isoformat()
    if today not in ("2026-12-03", "2026-12-04", "2026-12-05"):
        raise RuntimeError("probe is permitted only on the three approved NZ dates")
    previous = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if today in previous:
        print(json.dumps({"date_nz": today, "status": "already_attempted"}))
        return 0
    environment = env_values()
    host = environment["DATABRICKS_HOST"]
    token = environment["DATABRICKS_TOKEN"]
    encoded = base64.b64encode(b"print('ok')\n").decode()
    call(host, token, "POST", "/api/2.0/workspace/import", {
        "path": NOTEBOOK, "format": "SOURCE", "language": "PYTHON",
        "content": encoded, "overwrite": True,
    })
    # Write the attempt marker before submitting; an ambiguous transport result
    # must never cause an automatic second compute run that day.
    previous[today] = {"status": "submission_attempted"}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(previous, sort_keys=True), encoding="utf-8")
    try:
        result = call(host, token, "POST", "/api/2.1/jobs/runs/submit", {
            "run_name": "akl-bus-reliability-compute-probe",
            "timeout_seconds": 300,
            "tasks": [{"task_key": "ok", "notebook_task": {"notebook_path": NOTEBOOK},
                       "environment_key": "default"}],
            "environments": [{"environment_key": "default", "spec": {"client": "2"}}],
        })
    except urllib.error.HTTPError as exc:
        try:
            error = json.loads(exc.read() or b"{}")
        except json.JSONDecodeError:
            error = {}
        status = str(error.get("error_code") or f"HTTP_{exc.code}")
        previous[today] = {"status": status}
        STATE.write_text(json.dumps(previous, sort_keys=True), encoding="utf-8")
        print(json.dumps({"date_nz": today, "status": status}))
        return 0
    except urllib.error.URLError:
        previous[today] = {"status": "transport_unknown"}
        STATE.write_text(json.dumps(previous, sort_keys=True), encoding="utf-8")
        print(json.dumps({"date_nz": today, "status": "transport_unknown"}))
        return 0
    run_id = result["run_id"]
    for _ in range(30):
        run = call(host, token, "GET", "/api/2.1/jobs/runs/get?" + urllib.parse.urlencode(
            {"run_id": run_id}
        ))
        state = run.get("state", {})
        if state.get("life_cycle_state") in ("TERMINATED", "INTERNAL_ERROR", "SKIPPED"):
            status = str(state.get("result_state") or state.get("life_cycle_state"))
            previous[today] = {"status": status}
            STATE.write_text(json.dumps(previous, sort_keys=True), encoding="utf-8")
            print(json.dumps({"date_nz": today, "status": status}))
            return 0
        time.sleep(15)
    previous[today] = {"status": "submitted_pending"}
    STATE.write_text(json.dumps(previous, sort_keys=True), encoding="utf-8")
    print(json.dumps({"date_nz": today, "status": "submitted_pending"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
