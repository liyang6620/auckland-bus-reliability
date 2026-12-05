"""Static M3 data cannot silently change the approved fixed gold or leak masked values."""

from __future__ import annotations

import gzip
import hashlib
import json
import random
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "data"
HIDDEN = {
    "median_delay_seconds", "p90_delay_seconds",
    "median_headway_seconds", "p90_headway_seconds",
}


def read(path: Path):  # noqa: ANN201
    return json.loads(path.read_text(encoding="utf-8"))


def test_shards_preserve_approved_groups_and_masked_values() -> None:
    manifest = read(DATA / "manifest.json")
    assert manifest["groups"] == 47_728
    assert manifest["source_gold_sha256"] == (
        "7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e"
    )
    route_index = read(DATA / "route-index.json")
    assert len(route_index) == 535
    for file_record in manifest["files"]:
        content = (DATA / file_record["path"]).read_bytes()
        assert len(content) == file_record["bytes"]
        assert hashlib.sha256(content).hexdigest() == file_record["sha256"]
    total = 0
    unknown = 0
    for route in route_index:
        path = DATA / route["path"]
        assert len(gzip.compress(path.read_bytes(), compresslevel=9, mtime=0)) <= 100_000
        payload = read(path)
        assert payload["mode"] == route["mode"]
        total += len(payload["groups"])
        if route["category"] == "not_in_archived_timetable":
            unknown += 1
            assert route["label"].startswith("Service S")
            assert "Unknown route" not in route["label"]
            for group in payload["groups"]:
                assert group["coverage_status"] == "Cannot be calculated"
                assert "coverage" not in group
                assert "eligible_count" not in group
        for group in payload["groups"]:
            if group["status"] == "Not enough observed data":
                assert not (HIDDEN & group.keys())
    assert total == 47_728
    assert unknown == 317


def test_sampled_groups_match_fixed_gold() -> None:
    fixed_gold = ROOT / "data" / "stage2-final-local" / "metrics.json"
    if not fixed_gold.is_file():
        pytest.skip("private fixed gold is available only for local acceptance")
    gold = read(fixed_gold)
    route_index = read(DATA / "route-index.json")
    by_route = {route["id"]: route["path"] for route in route_index}
    random_generator = random.Random(20261120)
    for source in random_generator.sample(gold, 40):
        payload = read(DATA / by_route[source["route_id"]])
        group = next(
            item for item in payload["groups"]
            if (item["direction_id"], item["stop_id"], item["time_period"])
            == (source["direction_id"], source["stop_id"], source["time_period"])
        )
        assert group["observed_count"] == source["observed_count"]
        if source["data_status"] == "insufficient observed data":
            assert group["status"] == "Not enough observed data"
        else:
            for field in HIDDEN:
                if source[field] is not None:
                    assert group[field] == round(float(source[field]), 2)


def test_stop_links_and_search_samples() -> None:
    routes = read(DATA / "route-index.json")
    stops = [stop for index in range(4) for stop in read(DATA / f"stop-index-{index}.json")]
    route = next(route for route in routes if route["short_name"] == "101")
    assert "101" in route["label"]
    sample_stop = next(stop for stop in stops if "Point Chevalier" in stop["name"])
    assert "Point Chevalier" in sample_stop["name"]
    for stop in random.Random(101).sample(stops, 10):
        for route_id in stop["routes"][:3]:
            payload = read(DATA / next(r["path"] for r in routes if r["id"] == route_id))
            assert any(group["stop_id"] == stop["id"] for group in payload["groups"])


def test_home_numbers_exclude_missing_timetable_routes() -> None:
    summary = read(DATA / "summary.json")
    assert summary["timetabled"]["insufficient_groups"] == 33_349
    assert summary["timetabled"]["groups"] == 40_443
    assert summary["timetabled"]["observed_count"] == 1_108_766
    assert summary["timetabled"]["eligible_count"] == 2_965_527
    assert summary["ranking"]["qualifying_routes"] == 11
    assert summary["modes"]["bus"] == {
        "groups": 39_294, "eligible_count": 2_895_407,
        "observed_count": 1_052_604, "insufficient_groups": 32_873,
        "coverage": 0.363543, "insufficient_share": 0.836591,
    }
    assert summary["modes"]["train"]["observed_count"] == 55_240
    assert summary["modes"]["train"]["eligible_count"] == 62_931
    assert summary["modes"]["ferry"]["observed_count"] == 922
    assert summary["modes"]["ferry"]["eligible_count"] == 7_189
    assert len(summary["ranking"]["bus_rows"]) == 8
    assert len(summary["ranking"]["train_rows"]) == 3
    assert {next(route for route in read(DATA / "route-index.json")
                 if route["id"] == row["route_id"])["short_name"]
            for row in summary["ranking"]["bus_rows"]} == {
                "27T", "866", "997", "CTY", "NX1", "NX2", "RBS", "WX1",
            }
    assert all(
        not row["route_id"].startswith("S") or row["route_id"] == "S-C-201"
        for row in summary["ranking"]["rows"]
    )


def test_first_screen_and_shard_gzip_budgets() -> None:
    first_screen = [
        ROOT / "site" / "index.html", ROOT / "site" / "style.css",
        ROOT / "site" / "app.js", DATA / "summary.json", DATA / "route-index.json",
        *sorted((ROOT / "site" / "vendor" / "doto").glob("*.woff2")),
        *sorted((ROOT / "site" / "vendor" / "barlow").glob("*.woff2")),
        *sorted((ROOT / "site" / "vendor" / "barlowcondensed").glob("*.woff2")),
    ]
    transferred = sum(
        len(gzip.compress(path.read_bytes(), compresslevel=9, mtime=0))
        for path in first_screen
    )
    assert transferred <= 500_000
    assert all(
        len(gzip.compress((DATA / f"stop-index-{index}.json").read_bytes(),
                          compresslevel=9, mtime=0)) <= 80_000
        for index in range(4)
    )
