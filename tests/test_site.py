"""Guard the M3 board shell and static data boundaries."""

import json
from html.parser import HTMLParser
from pathlib import Path


class FooterParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_footer = False
        self.lines: list[str] = []
        self.links: list[str] = []
        self.in_paragraph = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "footer" and values.get("class") == "colophon":
            self.in_footer = True
        elif self.in_footer and tag == "p":
            self.in_paragraph = True
            self.lines.append("")
        elif self.in_footer and tag == "a":
            self.links.append(values.get("href") or "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "p":
            self.in_paragraph = False
        elif tag == "footer":
            self.in_footer = False

    def handle_data(self, data: str) -> None:
        if self.in_footer and self.in_paragraph:
            self.lines[-1] += data


def test_footer_author_and_existing_attributions() -> None:
    footer = FooterParser()
    footer.feed(Path("site/index.html").read_text(encoding="utf-8"))
    assert footer.lines[0] == "Made by Yang Li · GitHub"
    assert "https://github.com/liyang6620/auckland-bus-reliability" in footer.links
    assert "Contains data sourced from Auckland Transport" in footer.lines[1]
    assert "CC BY 4.0" in footer.lines[1]
    assert footer.lines[2].startswith(
        "Independent project, not affiliated with Auckland Transport. Map data © "
    )
    assert "OpenStreetMap contributors" in footer.lines[2]


def test_site_uses_split_data_and_local_vendor() -> None:
    html = Path("site/index.html").read_text(encoding="utf-8")
    app = Path("site/app.js").read_text(encoding="utf-8")
    assert "route-index.json" in app and "summary.json" in app
    assert "metrics.json" not in app
    assert "too few seen" in app and "Cannot be calculated" in app
    assert "vendor/leaflet-1.9.4/leaflet.js" in app
    assert "tile.openstreetmap.org" in app
    assert "Independent project, not affiliated with Auckland Transport" in html
    assert "CC BY 4.0" in html and "Skip to content" in html
    assert "https://unpkg.com" not in html + app
    assert "mock.js" not in html + app and "mock-data.js" not in html + app
    assert "board.js" not in html + app


def test_redirects_and_four_cell_states() -> None:
    app = Path("site/app.js").read_text(encoding="utf-8")
    assert 'hash==="charts"' in app and 'hash==="ranking"' in app
    assert 'hash==="how"' in app and '#method' in app
    for phrase in ("trip start — rarely reported", "no scheduled service",
                   "no observations", "too few seen"):
        assert phrase in app
    assert "free Databricks workspace was disabled" in app
    assert '"s-dist","s-periods","s-seen","s-routes"' in app


def test_board_led_sign_stop_and_map_contracts() -> None:
    app = Path("site/app.js").read_text(encoding="utf-8")
    style = Path("site/style.css").read_text(encoding="utf-8")
    summary = json.loads(Path("site/data/summary.json").read_text(encoding="utf-8"))
    assert 'replaceAll(".", \'<span class="dp" aria-hidden="true">.</span>\')' in app
    assert '.sign-dest' in app and 'Q(".sign-dest").textContent' in app
    assert (
        'route.groups.some((group)=>group.stop_id===id&&group.direction_id===direction.id)'
        in app
    )
    assert 'first:orderedStops(route,direction)[0]===id' in app
    assert 'item.direction_id===direction.id&&item.time_period===period' in app
    assert 'token("--dot-early")' in app and 'token("--panel")' in app
    assert 'href="#home/s-dist"' in app and 'href="#home/s-routes"' in app
    assert 'data-label="Confirmed"' in app and 'data-label="Coverage"' in app
    assert 'content:attr(data-label)' in style
    assert summary["hero"]["number"] == "59.1%"
    assert summary["hero"]["early_late_ratio_excluding_final"] == 2.95


def test_board_fonts_are_local_and_source_serif_removed() -> None:
    style = Path("site/style.css").read_text(encoding="utf-8")
    for family in ("doto", "barlow", "barlowcondensed"):
        assert (Path("site/vendor") / family / "OFL.txt").is_file()
    assert "Source Serif 4" not in style
    assert "fonts.googleapis.com" not in style
    assert not Path("site/vendor/source-serif-4").exists()


def test_bus_mode_totals_and_route_index_endpoints() -> None:
    data = Path("site/data")
    summary = json.loads((data / "summary.json").read_text(encoding="utf-8"))
    bus = summary["modes"]["bus"]
    assert (bus["observed_count"], bus["eligible_count"], bus["groups"],
            bus["insufficient_groups"]) == (1_052_604, 2_895_407, 39_294, 32_873)
    assert (summary["modes"]["train"]["observed_count"],
            summary["modes"]["train"]["eligible_count"]) == (55_240, 62_931)
    assert (summary["modes"]["ferry"]["observed_count"],
            summary["modes"]["ferry"]["eligible_count"]) == (922, 7_189)
    index = json.loads((data / "route-index.json").read_text(encoding="utf-8"))
    routes = {route["id"]: route for route in index}
    assert routes["NX1-203"]["mode"] == "bus"
    assert " → " in routes["NX1-203"]["endpoints"]
    assert routes["S001-203"]["mode"] == "not_in_archived_timetable"
    assert {routes[row["route_id"]]["short_name"]
            for row in summary["ranking"]["bus_rows"]} == {
                "27T", "866", "997", "CTY", "NX1", "NX2", "RBS", "WX1",
            }
