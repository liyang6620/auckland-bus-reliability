"""Deterministic gold normalization for cross-target replay."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from .contracts import GOLD_COLUMNS


def normalized_gold_bytes(rows: Iterable[Mapping[str, Any]]) -> bytes:
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for column in GOLD_COLUMNS:
            value = row.get(column)
            item[column] = round(value, 9) if isinstance(value, float) else value
        normalized.append(item)
    normalized.sort(key=lambda row: (row["route_id"], row["direction_id"], row["stop_id"]))
    return (json.dumps(normalized, sort_keys=True, separators=(",", ":")) + "\n").encode()


def normalized_gold_sha256(rows: Iterable[Mapping[str, Any]]) -> str:
    return hashlib.sha256(normalized_gold_bytes(rows)).hexdigest()
