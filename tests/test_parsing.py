from google.transit import gtfs_realtime_pb2

from aklbus.core.parsing import decode_combined_feed


def test_combined_feed_parser_derives_schedule() -> None:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = 100
    entity = feed.entity.add()
    entity.id = "e"
    entity.trip_update.trip.trip_id = "t"
    entity.trip_update.trip.route_id = "r"
    entity.trip_update.trip.start_date = "20261120"
    stop = entity.trip_update.stop_time_update.add()
    stop.stop_id = "s"
    stop.stop_sequence = 1
    stop.arrival.time = 95
    stop.arrival.delay = 5
    snapshot = decode_combined_feed(feed.SerializeToString(), captured_at=101)
    assert snapshot.feed_timestamp == 100
    assert snapshot.captured_at == 101
    assert snapshot.updates[0].scheduled_arrival_time == 90
    assert snapshot.updates[0].trip_start_date == "20261120"


def test_static_metadata_fills_missing_route_and_direction() -> None:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = 100
    entity = feed.entity.add()
    entity.id = "e"
    update = entity.trip_update
    update.trip.trip_id = "t"
    stop = update.stop_time_update.add()
    stop.stop_id = "s"
    stop.stop_sequence = 1
    stop.arrival.time = 95
    stop.arrival.delay = 5
    snapshot = decode_combined_feed(feed.SerializeToString(), trip_metadata={"t": ("70", 1)})
    assert snapshot.updates[0].route_id == "70"
    assert snapshot.updates[0].direction_id == 1
