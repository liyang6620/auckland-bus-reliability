#!/usr/bin/env python3
"""Compare the Compose gold export with the AWS-contract replay hash."""

from __future__ import annotations

import os
from pathlib import Path

from aklbus.adapters.replay import AwsContractReplayAdapter
from aklbus.core.normalization import normalized_gold_sha256
from scripts.e2e_replay import fixture


def main() -> int:
    root = Path(os.environ.get("AKLBUS_DATA_ROOT", "D:/akl-bus-reliability"))
    actual = (root / "site-data/gold.sha256").read_text(encoding="utf-8").strip()
    snapshots, eligible = fixture()
    expected_rows = AwsContractReplayAdapter().run(
        reversed(snapshots),
        eligible,
        {"70": "70"},
        {"stop-1": "Stop One", "stop-2": "Stop Two"},
    )
    expected = normalized_gold_sha256(row.as_row() for row in expected_rows)
    print(f"local_gold_sha256={actual}")
    print(f"aws_contract_gold_sha256={expected}")
    print(f"match={str(actual == expected).lower()}")
    return 0 if actual == expected else 1


if __name__ == "__main__":
    raise SystemExit(main())
