"""Local and AWS-contract replay adapters used for deterministic acceptance tests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from aklbus.core.contracts import GoldCoverage, Snapshot
from aklbus.core.metrics import calculate_gold
from aklbus.core.observed_arrivals import ObservedArrivalTracker


class LocalReplayAdapter:
    def run(
        self,
        snapshots: Iterable[Snapshot],
        eligible_counts: Mapping[tuple[str, int, str], int],
        route_names: Mapping[str, str] | None = None,
        stop_names: Mapping[str, str] | None = None,
    ) -> list[GoldCoverage]:
        tracker = ObservedArrivalTracker()
        for snapshot in snapshots:
            tracker.ingest(snapshot)
        return calculate_gold(tracker.observed, eligible_counts, route_names, stop_names)


class AwsContractReplayAdapter:
    """Models deterministic hourly manifest ordering without calling AWS."""

    def run(
        self,
        snapshots: Iterable[Snapshot],
        eligible_counts: Mapping[tuple[str, int, str], int],
        route_names: Mapping[str, str] | None = None,
        stop_names: Mapping[str, str] | None = None,
    ) -> list[GoldCoverage]:
        manifest_order = sorted(snapshots, key=lambda snapshot: snapshot.captured_at)
        tracker = ObservedArrivalTracker()
        for snapshot in manifest_order:
            tracker.ingest(snapshot)
        rows = calculate_gold(tracker.observed, eligible_counts, route_names, stop_names)
        return list(reversed(rows))  # normalization must remove storage ordering differences
