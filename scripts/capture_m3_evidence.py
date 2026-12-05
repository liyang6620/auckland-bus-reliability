"""Capture local M3 pages at desktop and 375 px mobile widths.

Requires optional Playwright Python package and an installed Edge browser.
Start a local web server bound to 127.0.0.1 before running.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = {
    "home-first": "#home",
    "home-full": "#home",
    "route-nx1-out": "#route/NX1-203",
    "route-nx1-in": "#route/NX1-203",
    "route-70-botany": "#route/70-205",
    "route-cty": "#route/CTY-202",
    "stop-britomart": "#stop/1420-5a7bc8d2",
    "routes": "#routes",
    "map-nx1": "#map",
    "map-cty": "#map",
    "method": "#method",
}




def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765/")
    parser.add_argument("--output", type=Path, default=Path("docs/evidence"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        for size, width in (("desktop", 1280), ("mobile", 375)):
            context = browser.new_context(viewport={"width": width, "height": 900})
            page = context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda error, target=errors: target.append(str(error)))
            for name, fragment in PAGES.items():
                page.goto(args.base + fragment, wait_until="networkidle", timeout=30_000)
                page.locator("main h1, main .route-no").first.wait_for(timeout=20_000)
                if name.startswith("map-"):
                    page.wait_for_timeout(1200)
                width_used = page.evaluate("document.documentElement.scrollWidth")
                if width_used > width + 1:
                    raise ValueError(f"{name} {size} horizontal overflow: {width_used} > {width}")
                if "Data unavailable" in page.locator("main").inner_text():
                    raise ValueError(f"{name} {size} did not load")
                if name == "home-first":
                    assert page.locator(".led-hero").inner_text() == "59.1%"
                    assert page.locator(".led-hero .dp").count() == 1
                    assert "59.1%" in page.locator(".head-main h1").get_attribute(
                        "aria-label"
                    )
                    page.locator("#q").fill("Point Chevalier")
                    page.locator("#suggestions a").first.wait_for()
                    assert "Point Chevalier" in page.locator("#suggestions").inner_text()
                    page.locator("#q").fill("")
                if name == "route-s":
                    assert "S001" in page.locator("main").inner_text()
                    assert "coverage cannot be calculated" in (
                        page.locator("main").inner_text().lower()
                    )
                if name.startswith("route-nx1"):
                    assert "too few seen" in page.locator("main").inner_text()
                    assert page.locator(".sign-dest").inner_text() == "BRITOMART"
                    assert page.locator(".dir-tabs button").first.inner_text() == (
                        "To Britomart (Lower Albert St)"
                    )
                    if size == "mobile":
                        page.locator(".period-tabs button").nth(2).click()
                        assert page.locator(".period-tabs button").nth(2).get_attribute(
                            "aria-pressed"
                        ) == "true"
                    if name == "route-nx1-in":
                        page.locator(".dir-tabs button").last.click()
                        assert page.locator(".dir-tabs button").last.get_attribute(
                            "aria-pressed"
                        ) == "true"
                        assert page.locator(".sign-dest").inner_text() == "ALBANY STATION"
                        assert page.locator(".dir-tabs button").last.inner_text() == (
                            "To Albany Station"
                        )
                    if size == "mobile":
                        page.locator(".period-tabs button").first.click()
                if name == "route-70-botany":
                    labels = [
                        button.inner_text()
                        for button in page.locator(".dir-tabs button").all()
                    ]
                    assert labels == [
                        "To Britomart", "To Botany"
                    ]
                    assert page.locator(".sign-dest").inner_text() == "BRITOMART"
                    page.locator(".dir-tabs button").last.click()
                    assert page.locator(".sign-dest").inner_text() == "BOTANY"
                if name == "route-cty":
                    assert page.locator(".dir-tabs button").first.inner_text() == "Loop"
                    assert page.locator(".sign-dest").inner_text() == "WYNYARD QUARTER"
                if name == "routes":
                    for mode in ("train", "ferry", "not_in_archived_timetable", "bus"):
                        button = page.locator(f'.filter-tabs button[data-mode="{mode}"]')
                        button.click()
                        assert button.get_attribute("aria-pressed") == "true"
                        assert page.locator("#route-list tr").count() > 0
                if name == "stop-britomart":
                    assert page.locator(".stop-grid .route-label").count() == 3
                    assert page.locator(".stop-grid .cell .why").first.inner_text() == (
                        "trip start — rarely reported"
                    )
                if name == "map-cty":
                    page.locator("#map-route").select_option("CTY-202")
                if name.startswith("map-"):
                    assert page.locator("#map-direction option").count() > 0
                    assert page.locator("#map-period option").count() == 4
                    assert page.locator("#map-list li").count() > 0
                    if name == "map-nx1":
                        labels = [
                            option.inner_text()
                            for option in page.locator("#map-direction option").all()
                        ]
                        assert labels == [
                            "To Britomart (Lower Albert St)", "To Albany Station"
                        ]
                        outbound = page.locator("#map-list li").first.inner_text()
                        page.locator("#map-direction").select_option(index=1)
                        assert page.locator("#map-list li").first.inner_text() != outbound
                        page.locator("#map-direction").select_option(index=0)
                    colours_am = page.locator(".leaflet-overlay-pane path").evaluate_all(
                        "nodes => nodes.map(node => node.getAttribute('stroke'))"
                    )
                    page.locator("#map-period").select_option("2")
                    colours_pm = page.locator(".leaflet-overlay-pane path").evaluate_all(
                        "nodes => nodes.map(node => node.getAttribute('stroke'))"
                    )
                    assert colours_am != colours_pm
                    page.locator("#map-period").select_option("0")
                page.screenshot(path=str(args.output / f"m3b-{name}-{size}.png"),
                                full_page=name != "home-first")
                if name == "home-first" and size == "desktop":
                    page.locator(".led-hero").screenshot(
                        path=str(args.output / "m3b-led-decimal-detail.png")
                    )
                if name == "home-first":
                    page.locator("#q").fill("101")
                    page.locator("#suggestions a").first.wait_for()
                    page.locator("#q").press("ArrowDown")
                    page.keyboard.press("Enter")
                    page.locator(".route-no").filter(has_text="101").wait_for()
            for old, expected in (
                ("#s-dist", "#home/s-dist"),
                ("#charts", "#home/s-dist"),
                ("#ranking", "#home/s-routes"),
                ("#how", "#method"),
            ):
                page.goto(args.base + old, wait_until="networkidle")
                page.wait_for_url("**/" + expected)
            page.goto(args.base + "#home", wait_until="networkidle")
            page.locator(".toc a").first.click()
            page.wait_for_url("**/#home/s-dist")
            assert page.evaluate("window.scrollY") > 100
            for missing, phrase in (
                ("#route/missing", "No route with this ID in the measured week."),
                ("#stop/missing", "No stop with this ID in the measured week."),
            ):
                page.goto(args.base + missing, wait_until="networkidle")
                assert phrase in page.locator("main").inner_text()
                assert page.locator("main h1").inner_text() == (
                    "Route not found" if missing.startswith("#route") else "Stop not found"
                )
                assert page.locator('main a[href="#routes"]').count() == 1
            page.goto(args.base + "#route/S001-203", wait_until="networkidle")
            assert page.locator(".dir-tabs button").first.inner_text().startswith("To ")
            assert page.locator(".sign-dest").inner_text() == (
                page.locator(".dir-tabs button").first.inner_text()[3:].upper()
            )
            if errors:
                raise ValueError(f"browser errors on {size}: {errors}")
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
