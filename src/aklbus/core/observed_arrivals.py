"""Strict observed-arrival state machine.

Future Trip Update times remain predictions. An update is finalized only when its
arrival time has elapsed or a later snapshot proves that the trip advanced past it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from typing import Any

from .contracts import ObservedArrival, Snapshot, StopUpdate
from .quality import metric_candidate_rejection


class ObservedArrivalTracker:
    def __init__(self, *, gtfs_version: str = "unknown") -> None:
        self._latest_by_trip: dict[
            tuple[str, str], dict[tuple[str, str, int], StopUpdate]
        ] = defaultdict(dict)
        self._observed: dict[tuple[str, str, int], ObservedArrival] = {}
        self._seen_observed: set[tuple[str, str, int]] = set()
        self._gtfs_version = gtfs_version

    @property
    def observed(self) -> tuple[ObservedArrival, ...]:
        return tuple(self._observed[key] for key in sorted(self._observed))

    def prune_before(self, service_date: str, arrival_epoch: int) -> None:
        """Retain the active service days needed across incremental hour boundaries."""
        active = {
            trip_key
            for trip_key, updates in self._latest_by_trip.items()
            if (trip_key[1] and trip_key[1] >= service_date)
            or (not trip_key[1] and any(
                (update.arrival_time or 0) >= arrival_epoch for update in updates.values()
            ))
        }
        self._latest_by_trip = defaultdict(
            dict,
            {key: value for key, value in self._latest_by_trip.items() if key in active},
        )
        self._observed = {
            key: value
            for key, value in self._observed.items()
            if (key[0], key[1]) in active
        }
        self._seen_observed = {
            key for key in self._seen_observed
            if key[1] >= service_date or (not key[1] and (key[0], key[1]) in active)
        }

    def dump_state(self) -> dict[str, Any]:
        """Serialize active trip evidence for the next scheduled processing run."""
        return {
            "version": 1,
            "gtfs_version": self._gtfs_version,
            "latest": [
                asdict(update)
                for updates in self._latest_by_trip.values()
                for update in updates.values()
            ],
            "observed": [asdict(item) for item in self._observed.values()],
        }

    def dump_compact_state(self) -> dict[str, Any]:
        """Persist only cross-hour prediction and deduplication evidence."""
        return {
            "version": 2,
            "gtfs_version": self._gtfs_version,
            "latest": [
                asdict(update)
                for updates in self._latest_by_trip.values()
                for update in updates.values()
                if update.key() not in self._seen_observed
            ],
            "seen": [list(key) for key in sorted(self._seen_observed)],
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> ObservedArrivalTracker:
        if state.get("version") not in (1, 2):
            raise ValueError("unsupported observed-arrival tracker state")
        tracker = cls(gtfs_version=str(state["gtfs_version"]))
        for values in state["latest"]:
            update = StopUpdate(**values)
            tracker._latest_by_trip[(update.trip_id, update.trip_start_date)][
                update.key()
            ] = update
        if state["version"] == 1:
            for values in state["observed"]:
                item = ObservedArrival(**values)
                key = (item.trip_id, item.trip_start_date, item.stop_sequence)
                tracker._observed[key] = item
                tracker._seen_observed.add(key)
        else:
            tracker._seen_observed = {
                (str(trip_id), str(start_date), int(sequence))
                for trip_id, start_date, sequence in state["seen"]
            }
        return tracker

    def ingest(self, snapshot: Snapshot) -> tuple[ObservedArrival, ...]:
        if snapshot.feed_timestamp <= 0:
            raise ValueError("feed_timestamp must be positive")
        newly_observed: list[ObservedArrival] = []
        by_trip: dict[tuple[str, str], list[StopUpdate]] = defaultdict(list)
        for update in snapshot.updates:
            if metric_candidate_rejection(update) is not None:
                continue
            trip_key = (update.trip_id, update.trip_start_date)
            by_trip[trip_key].append(update)
            self._latest_by_trip[trip_key][update.key()] = update
            if update.arrival_time is not None and update.arrival_time <= snapshot.feed_timestamp:
                observed = self._finalize(
                    update,
                    source="trip_update_time_elapsed",
                    confidence="high",
                    confirmed_at=snapshot.feed_timestamp,
                )
                if observed is not None:
                    newly_observed.append(observed)

        for trip_key, updates in by_trip.items():
            current_sequences = {update.stop_sequence for update in updates}
            frontier = min(current_sequences)
            candidates = [
                update
                for update in self._latest_by_trip[trip_key].values()
                if (
                    update.stop_sequence < frontier
                    or (
                        update.stop_sequence not in current_sequences
                        and any(sequence > update.stop_sequence for sequence in current_sequences)
                    )
                )
                and update.key() not in self._seen_observed
            ]
            for update in candidates:
                observed = self._finalize(
                    update,
                    source="trip_update_passed_stop",
                    confidence="medium",
                    confirmed_at=snapshot.feed_timestamp,
                )
                if observed is not None:
                    newly_observed.append(observed)

        return tuple(
            sorted(
                newly_observed,
                key=lambda item: (item.trip_id, item.trip_start_date, item.stop_sequence),
            )
        )

    def _finalize(
        self,
        update: StopUpdate,
        *,
        source: str,
        confidence: str,
        confirmed_at: int,
    ) -> ObservedArrival | None:
        if update.key() in self._seen_observed:
            return None
        if update.arrival_time is None or update.arrival_delay is None:
            return None
        observed = ObservedArrival(
            trip_id=update.trip_id,
            route_id=update.route_id,
            direction_id=update.direction_id,
            stop_id=update.stop_id,
            stop_sequence=update.stop_sequence,
            actual_arrival_time=update.arrival_time,
            arrival_delay=update.arrival_delay,
            scheduled_arrival_time=update.scheduled_arrival_time,
            source=source,  # type: ignore[arg-type]
            confidence=confidence,  # type: ignore[arg-type]
            confirmed_at=confirmed_at,
            gtfs_version=self._gtfs_version,
            trip_start_date=update.trip_start_date,
        )
        self._observed[update.key()] = observed
        self._seen_observed.add(update.key())
        return observed
