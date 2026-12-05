#!/usr/bin/env python3
"""Build bounded, deterministic static files from the approved fixed gold."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

GOLD_SHA = "7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e"
HIDDEN = (
    "median_delay_seconds", "p90_delay_seconds",
    "median_headway_seconds", "p90_headway_seconds",
)
PERIODS = ("AM peak", "Interpeak", "PM peak", "Evening/overnight")
RAW_OBJECTS = (830, 1440, 1440, 1440, 1439, 1331, 1440, 612)
STOP_SHARDS = 4


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def write_json(path: Path, value: object) -> dict[str, object]:
    document = canonical(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(document)
    return {"path": path.as_posix(), "bytes": len(document),
            "gzip_bytes": len(gzip.compress(document, compresslevel=9, mtime=0)),
            "sha256": hashlib.sha256(document).hexdigest()}


def gtfs_rows(archive: zipfile.ZipFile, name: str):  # noqa: ANN201
    return csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig"))


def gtfs_context(path: Path, wanted_routes: set[str]):  # noqa: ANN201
    with zipfile.ZipFile(path) as archive:
        routes = {row["route_id"]: row for row in gtfs_rows(archive, "routes.txt")}
        stops = {row["stop_id"]: row for row in gtfs_rows(archive, "stops.txt")}
        trips = {}
        for row in gtfs_rows(archive, "trips.txt"):
            if row["route_id"] in wanted_routes:
                trips[row["trip_id"]] = (
                    row["route_id"], int(row.get("direction_id") or 0),
                    row.get("trip_headsign") or "",
                )
        trip_stops: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for row in gtfs_rows(archive, "stop_times.txt"):
            trip = row["trip_id"]
            if trip in trips:
                trip_stops[trip].append((int(row["stop_sequence"]), row["stop_id"]))
    representative: dict[tuple[str, int], tuple[str, list[tuple[int, str]]]] = {}
    for trip, stops_for_trip in trip_stops.items():
        route, direction, _ = trips[trip]
        key = (route, direction)
        existing = representative.get(key)
        ordered = sorted(stops_for_trip)
        if existing is None or len(ordered) > len(existing[1]) or (
            len(ordered) == len(existing[1]) and trip < existing[0]
        ):
            representative[key] = (trip, ordered)
    return routes, stops, representative


def event_sequence_orders(event_dir: Path, wanted_routes: set[str]):  # noqa: ANN201
    """Get an explicitly approximate order for routes absent from archived GTFS."""
    counts: Counter[tuple[str, int, str, int]] = Counter()
    for path in sorted(event_dir.rglob("*.jsonl.gz")):
        if len(path.name) != 19 or not path.name[:10].isdecimal():
            continue
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if '"route_id":"S' not in line:
                    continue
                row = json.loads(line)
                if row.get("record_type") not in ("arrival", "eligible"):
                    continue
                route = str(row["route_id"])
                if route in wanted_routes:
                    counts[(route, int(row["direction_id"]), str(row["stop_id"]),
                            int(row["stop_sequence"]))] += 1
    best: dict[tuple[str, int, str], tuple[int, int]] = {}
    for (route, direction, stop, sequence), count in counts.items():
        key = (route, direction, stop)
        previous = best.get(key)
        if previous is None or count > previous[1] or (
            count == previous[1] and sequence < previous[0]
        ):
            best[key] = (sequence, count)
    return {key: item[0] for key, item in best.items()}


def display_route(short: str, category: str) -> str:
    if category == "not_in_archived_timetable":
        return f"Service {short} (not in archived timetable)"
    return f"Route {short}"


def rounded(value: object, digits: int = 2) -> float | None:
    return None if value is None else round(float(value), digits)


def public_group(source: dict[str, object], category: str) -> dict[str, object]:
    insufficient = source["data_status"] == "insufficient observed data"
    if not insufficient and (
        float(source["coverage"] or 0) < 0.5 or int(source["observed_count"]) < 2
    ):
        raise ValueError("source gold evidence label contradicts threshold")
    group: dict[str, object] = {
        "direction_id": source["direction_id"],
        "stop_id": source["stop_id"],
        "time_period": source["time_period"],
        "observed_count": source["observed_count"],
        "status": "Not enough observed data" if insufficient else "Observed arrivals",
    }
    if category == "timetabled":
        group["eligible_count"] = source["eligible_count"]
        group["coverage"] = rounded(source["coverage"], 4)
    else:
        group["coverage_status"] = "Cannot be calculated"
    if not insufficient:
        for field in HIDDEN:
            if source[field] is not None:
                group[field] = rounded(source[field])
    return group


def endpoints(label: str) -> str:
    plain = label.split(" Via ", 1)[0]
    if " To " in plain:
        start, end = plain.split(" To ", 1)
        if start.startswith("Pt "):
            start = "Point " + start[3:]
        return f"{start} → {end}"
    return plain


def build(gold_path: Path, on_time_path: Path, daily_path: Path, gtfs_path: Path,
          events: Path, output: Path, bus_stats_path: Path) -> dict[str, object]:
    source_result = json.loads((gold_path.parent / "result.json").read_text("utf-8"))
    if source_result["gold_groups"] != 47_728 or source_result["gold_sha256"] != GOLD_SHA:
        raise ValueError("approved fixed-gold source hash or group count differs")
    gold = json.loads(gold_path.read_text("utf-8"))
    if len(gold) != 47_728:
        raise ValueError("gold group count differs")
    on_time = json.loads(on_time_path.read_text("utf-8"))
    if on_time["strict_observed"] != 1_125_142:
        raise ValueError("strict event count differs")
    daily = json.loads(daily_path.read_text("utf-8"))
    if not daily["timetable_only"]:
        raise ValueError("daily coverage must exclude non-timetable routes")
    bus_stats = json.loads(bus_stats_path.read_text("utf-8"))
    if (bus_stats["eligible_count"], bus_stats["strict_observed"]) != (2_895_407, 1_052_604):
        raise ValueError("bus event totals differ from PM check")
    groups_by_route: dict[str, list[dict[str, object]]] = defaultdict(list)
    stop_routes: dict[str, set[str]] = defaultdict(set)
    for row in gold:
        route = str(row["route_id"])
        groups_by_route[route].append(row)
        stop_routes[str(row["stop_id"])].add(route)
    route_meta, stop_meta, representative = gtfs_context(
        gtfs_path, set(groups_by_route)
    )
    route_modes = {route: {"3": "bus", "2": "train", "4": "ferry"}.get(
        meta.get("route_type", ""), "other"
    ) for route, meta in route_meta.items()}
    unmatched = set(groups_by_route) - set(route_meta)
    if len(groups_by_route) != 535 or len(unmatched) != 317 or not all(
        route.startswith("S") for route in unmatched
    ):
        raise ValueError("S-route classification differs from approved data")
    approximate = event_sequence_orders(events, unmatched)
    outputs: list[dict[str, object]] = []
    route_index: list[dict[str, object]] = []
    route_eligibility: dict[str, tuple[int, int]] = {}
    stop_index_shards: list[list[dict[str, object]]] = [[] for _ in range(STOP_SHARDS)]

    for route in sorted(groups_by_route):
        source = groups_by_route[route]
        category = "not_in_archived_timetable" if route in unmatched else "timetabled"
        # The archived gold has "Unknown route" for every unmatched S ID.
        # Display its source service code without claiming an AT route name.
        short = (route.split("-", 1)[0] if category == "not_in_archived_timetable"
                 else str(source[0]["route_short_name"]))
        route_label = display_route(short, category)
        meta = route_meta.get(route, {})
        mode = route_modes.get(route, "not_in_archived_timetable")
        directions: list[dict[str, object]] = []
        for direction in sorted({int(row["direction_id"]) for row in source}):
            direction_rows = [row for row in source if int(row["direction_id"]) == direction]
            label = str(direction_rows[0]["direction_label"])
            stops_for_direction = {str(row["stop_id"]) for row in direction_rows}
            order: list[dict[str, object]] = []
            if category == "timetabled":
                trip = representative.get((route, direction))
                if trip is not None:
                    seen = set()
                    for sequence, stop in trip[1]:
                        if stop in stops_for_direction and stop not in seen:
                            order.append({"stop_id": stop, "sequence": sequence})
                            seen.add(stop)
            else:
                order = [
                    {"stop_id": stop, "sequence": approximate[(route, direction, stop)]}
                    for stop in stops_for_direction
                    if (route, direction, stop) in approximate
                ]
                order.sort(key=lambda item: (item["sequence"], item["stop_id"]))
            ordered_ids = {str(item["stop_id"]) for item in order}
            directions.append({
                "id": direction, "label": label,
                "endpoints": endpoints(label) if category == "timetabled" else "",
                "order_source": "GTFS representative trip" if category == "timetabled"
                else "Approximate order from observed trip sequences",
                "stop_order": order,
                "unordered_stop_ids": sorted(stops_for_direction - ordered_ids),
            })
        public = {
            "id": route, "short_name": short, "label": route_label,
            "long_name": meta.get("route_long_name") or "",
            "category": category, "mode": mode,
            "gtfs_version": source[0]["gtfs_version"],
            "directions": directions,
            "groups": [
                public_group(row, category)
                for row in sorted(source, key=lambda item: (
                    int(item["direction_id"]), str(item["stop_id"]),
                    str(item["time_period"]),
                ))
            ],
        }
        filename = hashlib.sha256(route.encode()).hexdigest()[:16] + ".json"
        record = write_json(output / "routes" / filename, public)
        if record["gzip_bytes"] > 100_000:
            raise ValueError("one route shard exceeds 100 KB gzip")
        outputs.append(record)
        route_index.append({
            "id": route, "short_name": short, "label": route_label,
            "long_name": public["long_name"], "category": category, "mode": mode,
            "endpoints": directions[0]["endpoints"] if directions else "",
            "observed_count": sum(int(row["observed_count"]) for row in source),
            "eligible_count": (sum(int(row["eligible_count"]) for row in source)
                               if category == "timetabled" else None),
            "path": f"routes/{filename}",
        })
        if category == "timetabled":
            route_eligibility[route] = (
                sum(int(row["observed_count"]) for row in source),
                sum(int(row["eligible_count"]) for row in source),
            )

    for stop in sorted(stop_meta):
        meta = stop_meta[stop]
        entry = {
            "id": stop, "name": meta["stop_name"],
            "platform": meta.get("platform_code") or "",
            "lat": rounded(meta["stop_lat"], 5) if meta.get("stop_lat") else None,
            "lon": rounded(meta["stop_lon"], 5) if meta.get("stop_lon") else None,
            "routes": sorted(stop_routes.get(stop, set())),
        }
        shard = hashlib.sha256(stop.encode()).digest()[0] % STOP_SHARDS
        stop_index_shards[shard].append(entry)
    if not all(stop in stop_meta for stop in stop_routes):
        raise ValueError("gold stop missing from archived GTFS")
    outputs.append(write_json(output / "route-index.json", route_index))
    for shard, records in enumerate(stop_index_shards):
        record = write_json(output / f"stop-index-{shard}.json", records)
        if record["gzip_bytes"] > 80_000:
            raise ValueError("stop index shard exceeds 80 KB gzip")
        outputs.append(record)

    archive_rows = [row for row in gold if row["route_id"] in route_meta]
    s_rows = [row for row in gold if row["route_id"] in unmatched]
    eligible = sum(int(row["eligible_count"]) for row in archive_rows)
    observed = sum(int(row["observed_count"]) for row in archive_rows)
    masked = sum(row["data_status"] == "insufficient observed data" for row in archive_rows)
    if (eligible, observed, masked, len(archive_rows)) != (
        2_965_527, 1_108_766, 33_349, 40_443
    ):
        raise ValueError("corrected home scope differs from PM-approved values")
    headways = [
        float(row["median_headway_seconds"]) for row in archive_rows
        if row["data_status"] == "observed data"
        and row["median_headway_seconds"] is not None
    ]
    ranked = []
    for route, (count, denominator) in route_eligibility.items():
        if count < 100 or count / denominator < 0.5:
            continue
        delays = [
            float(row["median_delay_seconds"]) for row in groups_by_route[route]
            if row["data_status"] == "observed data"
            and row["median_delay_seconds"] is not None
        ]
        if not delays:
            continue
        punctuality = on_time["routes"][route]
        ranked.append({
            "route_id": route, "observed_count": count,
            "eligible_count": denominator, "coverage": count / denominator,
            "on_time_percent": punctuality["on_time_percent"],
            "median_of_stop_period_medians_seconds": statistics.median(delays),
        })
    ranked.sort(key=lambda item: item["route_id"])
    if len(ranked) != 11:
        raise ValueError("eligible ranking route count changed")
    daily_by_date: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for cell in daily["cells"]:
        totals = daily_by_date[str(cell["utc_day"])]
        totals[0] += int(cell["eligible"])
        totals[1] += int(cell["strict_observed"])
    daily_rows = [
        {
            "utc_day": day, "raw_objects": RAW_OBJECTS[index],
            "planned_raw_objects": 1440,
            "eligible_count": totals[0], "observed_count": totals[1],
            "coverage": totals[1] / totals[0] if totals[0] else 0,
            "boundary_day": index in (0, 7),
        }
        for index, (day, totals) in enumerate(sorted(daily_by_date.items()))
    ]
    summary = {
        "window_local": "20 Nov 11:12 pm – 27 Nov 11:12 pm NZDT",
        "window_utc": ["2026-11-20T10:12:00Z", "2026-11-27T10:12:00Z"],
        "source_gold_groups": len(gold),
        "source_gold_sha256": GOLD_SHA,
        "collection": {"received": 9972, "planned": 10080},
        "timetabled": {
            "routes": len(route_meta), "groups": len(archive_rows),
            "eligible_count": eligible, "observed_count": observed,
            "coverage": rounded(observed / eligible, 6), "insufficient_groups": masked,
            "insufficient_share": rounded(masked / len(archive_rows), 6),
            "median_group_headway_seconds": rounded(statistics.median(headways)),
            "headway_groups": len(headways),
        },
        "not_in_archived_timetable": {
            "routes": len(unmatched), "groups": len(s_rows),
            "strict_observed": sum(int(row["observed_count"]) for row in s_rows),
            "coverage_status": "Cannot be calculated",
        },
        "on_time": {
            "definition": "1 minute early to 5 minutes late, inclusive",
            "observed": on_time["strict_observed"], "on_time": on_time["on_time_count"],
            "percent": on_time["on_time_percent"],
            "periods": on_time["periods"],
            "delay_median_seconds": on_time["delay_median_seconds"],
            "delay_p90_seconds": on_time["delay_p90_seconds"],
        },
        "delay_distribution": on_time["delay_distribution"],
        "daily_utc": daily_rows,
        "ranking": {
            "minimum_observed": 100, "minimum_coverage": 0.5,
            "qualifying_routes": len(ranked), "rows": ranked,
        },
        "stop_index_shards": STOP_SHARDS,
        "route_index_path": "route-index.json",
    }
    mode_checks = {
        "bus": (39_294, 2_895_407, 1_052_604, 32_873),
        "train": (688, 62_931, 55_240, 112),
        "ferry": (461, 7_189, 922, 364),
    }
    modes = {}
    for mode, expected in mode_checks.items():
        rows = [row for row in gold if route_modes.get(str(row["route_id"])) == mode]
        groups = len(rows)
        expected_count = sum(int(row["eligible_count"]) for row in rows)
        seen = sum(int(row["observed_count"]) for row in rows)
        hidden = sum(row["data_status"] == "insufficient observed data" for row in rows)
        if (groups, expected_count, seen, hidden) != expected:
            raise ValueError(f"PM {mode} mode check differs")
        modes[mode] = {"groups": groups, "eligible_count": expected_count,
                       "observed_count": seen, "insufficient_groups": hidden,
                       "coverage": rounded(seen / expected_count, 6),
                       "insufficient_share": rounded(hidden / groups, 6)}
    summary["modes"] = modes
    summary["bus_story"] = bus_stats
    bus_on_time = bus_stats["distribution"]["on_time_-1_to_+5_minutes"]
    bus_total = bus_stats["strict_observed"]
    worst_period = min(bus_stats["periods"], key=lambda name: (
        bus_stats["periods"][name]["on_time_percent"]
    ))
    summary["hero"] = {
        "number": f"{100 * bus_on_time / bus_total:.1f}%",
        "sentence": (
            f"of confirmed bus arrivals were on time; the {worst_period} had the lowest share."
        ),
        "early_late_ratio_excluding_final": rounded(
            bus_stats["early_late"]["excluding_final"]["early"] /
            bus_stats["early_late"]["excluding_final"]["late"], 2,
        ),
    }
    bus_ranking = [row for row in ranked if route_modes[row["route_id"]] == "bus"]
    train_ranking = [row for row in ranked if route_modes[row["route_id"]] == "train"]
    if len(bus_ranking) != 8 or len(train_ranking) != 3 or {
        groups_by_route[row["route_id"]][0]["route_short_name"] for row in bus_ranking
    } != {"27T", "866", "997", "CTY", "NX1", "NX2", "RBS", "WX1"}:
        raise ValueError("PM ranking route check differs")
    summary["ranking"]["bus_rows"] = bus_ranking
    summary["ranking"]["train_rows"] = train_ranking
    outputs.append(write_json(output / "summary.json", summary))
    if sum(len(groups_by_route[route]) for route in groups_by_route) != 47_728:
        raise ValueError("route split did not retain all gold groups")
    manifest = {
        "schema_version": 1,
        "source_gold_sha256": GOLD_SHA,
        "source_gold_export_sha256": hashlib.sha256(gold_path.read_bytes()).hexdigest(),
        "source_gtfs_sha256": hashlib.sha256(gtfs_path.read_bytes()).hexdigest(),
        "source_on_time_sha256": hashlib.sha256(on_time_path.read_bytes()).hexdigest(),
        "source_daily_sha256": hashlib.sha256(daily_path.read_bytes()).hexdigest(),
        "source_bus_stats_sha256": hashlib.sha256(bus_stats_path.read_bytes()).hexdigest(),
        "route_files": len(groups_by_route), "groups": len(gold),
        "files": sorted(outputs, key=lambda record: str(record["path"])),
    }
    # Manifest paths are relative to the data directory, not host-specific.
    for record in manifest["files"]:
        record["path"] = Path(str(record["path"])).relative_to(output).as_posix()
    write_json(output / "manifest.json", manifest)
    return {
        "groups": len(gold), "routes": len(groups_by_route),
        "timetabled_routes": len(route_meta), "ranked_routes": len(ranked),
        "maximum_route_gzip_bytes": max(
            int(record["gzip_bytes"]) for record in outputs
            if str(record["path"]).endswith(".json")
            and str(record["path"]).replace("\\", "/").startswith("routes/")
        ),
        "manifest_sha256": hashlib.sha256(
            (output / "manifest.json").read_bytes()
        ).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--on-time", type=Path, required=True)
    parser.add_argument("--daily", type=Path, required=True)
    parser.add_argument("--gtfs", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--bus-stats", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not str(args.output.resolve()).upper().startswith("D:\\"):
        raise ValueError("site data must stay on D")
    print(json.dumps(build(args.gold, args.on_time, args.daily,
                           args.gtfs, args.events, args.output, args.bus_stats), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
