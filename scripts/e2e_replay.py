#!/usr/bin/env python3
"""Prove normalized gold equality across local and AWS-compatible adapter paths."""

from __future__ import annotations

import json

from aklbus.adapters.replay import AwsContractReplayAdapter, LocalReplayAdapter
from aklbus.core.contracts import Snapshot, StopUpdate
from aklbus.core.normalization import normalized_gold_sha256


def fixture() -> tuple[list[Snapshot], dict[tuple[str, int, str], int]]:
    first = StopUpdate("trip-a", "70", 0, "stop-1", 1, 1_010, 10, 1_000)
    future = StopUpdate("trip-a", "70", 0, "stop-2", 2, 1_080, 20, 1_060)
    second_bus = StopUpdate("trip-b", "70", 0, "stop-1", 1, 1_310, 10, 1_300)
    snapshots = [
        Snapshot(1_020, 1_021, (first, future)),
        Snapshot(1_100, 1_101, (future,)),
        Snapshot(1_320, 1_321, (second_bus,)),
    ]
    return snapshots, {("70", 0, "stop-1"): 2, ("70", 0, "stop-2"): 1}


def main() -> int:
    snapshots, eligible = fixture()
    route_names = {"70": "70"}
    stop_names = {"stop-1": "Stop One", "stop-2": "Stop Two"}
    local = LocalReplayAdapter().run(snapshots, eligible, route_names, stop_names)
    aws = AwsContractReplayAdapter().run(
        reversed(snapshots), eligible, route_names, stop_names
    )
    local_hash = normalized_gold_sha256(row.as_row() for row in local)
    aws_hash = normalized_gold_sha256(row.as_row() for row in aws)
    result = {
        "local_gold_sha256": local_hash,
        "aws_contract_gold_sha256": aws_hash,
        "match": local_hash == aws_hash,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
