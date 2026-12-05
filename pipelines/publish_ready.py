"""Validate gold and atomically publish its deterministic public JSON export."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable
from pathlib import Path

GOLD = "workspace.akl_bus_gold.route_stop_metrics_events"
EXPORT = Path("/Volumes/workspace/akl_bus_landing/realtime/exports/metrics.json")
MANIFEST = EXPORT.with_name("metrics.manifest.json")
MIN_COVERAGE = 0.5
MIN_OBSERVATIONS = 2
MASKED_FIELDS = (
    "median_delay_seconds",
    "p90_delay_seconds",
    "median_headway_seconds",
    "p90_headway_seconds",
)


def public_rows(source_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Apply the public evidence threshold and return deterministically ordered rows."""
    rows: list[dict[str, object]] = []
    for source in source_rows:
        row = dict(source)
        coverage = float(row.get("coverage") or 0)
        observed = int(row.get("observed_count") or 0)
        insufficient = coverage < MIN_COVERAGE or observed < MIN_OBSERVATIONS
        row["data_status"] = "insufficient observed data" if insufficient else "observed data"
        if insufficient:
            for field in MASKED_FIELDS:
                row[field] = None
        rows.append(row)
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, default=str))


def write_atomic(rows: Iterable[dict[str, object]], destination: Path = EXPORT) -> None:
    """Write a complete export, then replace the previous version in one rename."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write("[")
            for index, row in enumerate(rows):
                if index:
                    handle.write(",")
                handle.write(json.dumps(
                    row, sort_keys=True, separators=(",", ":"), default=str
                ))
            handle.write("]")
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def write_manifest(export: Path = EXPORT, manifest_path: Path = MANIFEST) -> dict[str, object]:
    """Publish the version marker last, after a complete JSON export exists."""
    document = export.read_bytes()
    manifest: dict[str, object] = {
        "version": hashlib.sha256(document).hexdigest(),
        "bytes": len(document),
    }
    temporary = manifest_path.with_name(f".{manifest_path.name}.tmp")
    temporary.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    os.replace(temporary, manifest_path)
    return manifest


def main() -> None:
    from pyspark.sql import SparkSession

    spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    invalid = spark.sql(
        """
        SELECT count(*) AS invalid_count
        FROM workspace.akl_bus_gold.route_stop_metrics_events
        WHERE observed_count < 0
           OR eligible_count < observed_count
           OR coverage < 0 OR coverage > 1
           OR median_headway_seconds < 0
        """
    ).first().invalid_count
    if invalid:
        raise RuntimeError(f"gold quality check failed for {invalid} rows")
    def rows():  # noqa: ANN202
        ordered = spark.table(GOLD).orderBy("route_id", "direction_id", "stop_id", "time_period")
        for row in ordered.toLocalIterator():
            yield public_rows([row.asDict(recursive=True)])[0]

    write_atomic(rows())
    write_manifest()


if __name__ == "__main__":
    main()
