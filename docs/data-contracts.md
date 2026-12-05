# Shared data contracts

These logical contracts are owned by `src/aklbus/core` and are identical for local and
AWS/Databricks adapters. Storage-specific metadata may be added with an `adapter_`
prefix but cannot alter these fields or their meaning.

## Bronze stop update

| Field | Type | Rule |
|---|---|---|
| `feed_timestamp` | integer seconds UTC | Required, positive |
| `captured_at` | integer seconds UTC | Required, no earlier than feed timestamp by an unreasonable amount |
| `trip_id` | string | Required for metric candidates |
| `route_id` | string | Required for grouping |
| `direction_id` | integer | `0` or `1`; `-1` means source missing and is excluded from metrics |
| `stop_id` | string | Required for stop metrics |
| `stop_sequence` | integer | Required, positive, monotonic within a supplied trip sequence |
| `arrival_time` | integer seconds UTC or null | Future values remain predictions |
| `arrival_delay` | integer seconds or null | Used only after observation confirmation |
| `scheduled_arrival_time` | integer seconds UTC or null | Derived as arrival time minus delay when both exist |
| `trip_start_date` | GTFS `YYYYMMDD` string | Service-day identity; prevents repeated daily trip IDs from colliding |

Bronze preserves predictions and validation failures for diagnostics. It never labels a
future event as observed.

## Silver observed arrival

| Field | Type | Rule |
|---|---|---|
| Route/trip/stop identity fields | as bronze | Required |
| `actual_arrival_time` | integer seconds UTC | Last valid supplied arrival time; sequence-confirmed rows can remain predictions |
| `arrival_delay` | integer seconds | Required |
| `scheduled_arrival_time` | integer seconds UTC or null | Retained provenance |
| `source` | enum | `trip_update_time_elapsed` or `trip_update_passed_stop` |
| `confidence` | enum | `high` for elapsed time; `medium` for sequence advance |
| `confirmed_at` | integer seconds UTC | Snapshot that proved observation |
| `gtfs_version` | string | SHA-256 version of the joined static AT GTFS archive |

Primary-key candidate: `(trip_id, stop_sequence)`. Reprocessing must be idempotent.
Trip disappearance alone is not proof of passage. A future prediction enters silver
only when a later snapshot advances beyond it. Sequence advancement proves passage,
but does not turn the last pre-stop prediction into a measured arrival: those rows are
retained as medium-confidence diagnostics and are excluded from primary metrics.

## Gold route/direction/stop coverage

| Field | Type | Rule |
|---|---|---|
| `route_id`, `direction_id`, `stop_id`, `time_period` | grouping key | Required; scheduled-arrival period uses Pacific/Auckland |
| `route_short_name`, `stop_name` | display label | From static GTFS routes/stops |
| `direction_label`, `platform_code` | disambiguation label | Dominant GTFS headsign and stop platform code |
| `gtfs_version` | string | Static feed version used by the aggregate |
| `eligible_count` | integer | Scheduled events in the selected service/time window |
| `observed_count` | integer | High-confidence elapsed-time silver events used by primary metrics |
| `low_confidence_count` | integer | Sequence-confirmed diagnostics excluded from primary metrics |
| `coverage` | decimal | `observed_count / eligible_count`, always displayed |
| `median_delay_seconds`, `p90_delay_seconds` | decimal or null | Null when no observed events |
| `median_headway_seconds`, `p90_headway_seconds` | decimal or null | Null until two accepted arrivals exist |

Public output must suppress delay and headway values when the later ADR-defined sample
and coverage thresholds fail. It publishes only counts, coverage, and an “insufficient
observed data” state for such rows.

## Core quality checks

- reject missing trip/route/stop identity from metric candidates;
- reject non-positive stop sequence or feed timestamp;
- deduplicate the silver primary key deterministically;
- never accept `arrival.time > feed.header.timestamp` without later sequence evidence;
- count every excluded event by reason;
- require `0 <= observed_count <= eligible_count` and `0 <= coverage <= 1`;
- require non-negative headways and flag out-of-order arrival data;
- normalize column order, nulls, floating precision, and row order before replay hashes.

