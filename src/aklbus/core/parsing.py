"""Decode GTFS-Realtime without any cloud runtime dependency."""

from __future__ import annotations

from collections.abc import Mapping

from google.transit import gtfs_realtime_pb2

from .contracts import Snapshot, StopUpdate


def decode_combined_feed(
    payload: bytes,
    captured_at: int | None = None,
    trip_metadata: Mapping[str, tuple[str, int]] | None = None,
) -> Snapshot:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(payload)
    feed_timestamp = int(feed.header.timestamp)
    updates: list[StopUpdate] = []
    for entity in feed.entity:
        if not entity.HasField("trip_update"):
            continue
        trip_update = entity.trip_update
        trip = trip_update.trip
        trip_id = trip.trip_id
        if not trip_id:
            continue
        static_route, static_direction = (trip_metadata or {}).get(trip_id, ("", -1))
        route_id = trip.route_id or static_route
        direction_id = int(trip.direction_id) if trip.HasField("direction_id") else static_direction
        for item in trip_update.stop_time_update:
            if not item.stop_sequence:
                continue
            arrival_time = None
            arrival_delay = None
            if item.HasField("arrival"):
                if item.arrival.HasField("time"):
                    arrival_time = int(item.arrival.time)
                if item.arrival.HasField("delay"):
                    arrival_delay = int(item.arrival.delay)
            scheduled = (
                arrival_time - arrival_delay
                if arrival_time is not None and arrival_delay is not None
                else None
            )
            updates.append(
                StopUpdate(
                    trip_id=trip_id,
                    route_id=route_id,
                    direction_id=direction_id,
                    stop_id=item.stop_id,
                    stop_sequence=int(item.stop_sequence),
                    arrival_time=arrival_time,
                    arrival_delay=arrival_delay,
                    scheduled_arrival_time=scheduled,
                    trip_start_date=trip.start_date,
                )
            )
    return Snapshot(
        feed_timestamp=feed_timestamp,
        captured_at=captured_at or feed_timestamp,
        updates=tuple(updates),
    )
