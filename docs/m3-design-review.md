# M3 design gate — one-page decision

**PM conditional approval correction (2026-12-03):** Separate all 317
S-prefixed route IDs absent from the archived timetable. For the 218
timetabled routes, home coverage is **37.3885%** (1,108,766 / 2,965,527)
and insufficient groups are **82.4593%** (33,349 / 40,443). The 16,376
strict observations from the other routes are **1.4555%** of all 1,125,142
strict observations; all-arrival on-time remains 59.932%. These services
show **“Cannot be calculated”** coverage, are excluded from map colouring
and ranking, and retain separately labelled observed counts and delay where
the gold evidence rule permits. Current official GTFS version
`VDV_EOD_119_4_D_341.08584054030228886245215037270CU02` (downloaded
2026-12-03, SHA-256 `5e84ac031124b5c75443bb28d55efdd4b34c2ba0280048d6f0a4a4d9a68da845`)
contains zero S-prefixed route IDs; archived GTFS contains zero too. No
reliable AT name mapping was found, so the display fallback is
**“Service S001 (not in archived timetable)”**. This does not assert
that the service is a school bus. The fixed gold and its hash are unchanged.

**Approve the proposed static redesign only.** No live site, AWS resource,
Terraform, data definition or fee change is included. Full measurements and
policy quotes are in [the evidence appendix](m3-design-evidence.md).

| Topic | Proposed decision |
|---|---|
| Reader path | Home explains **window → finding → limitation** in ten seconds, then route/stop autocomplete leads to Routes, Stops, Map and How it works. Route view has direction, four local periods, labelled median/P90 delay and headway, coverage, and ordered stop list. Stop view compares passing routes. Charts have tables; map failure leaves search/list usable. |
| Home facts | Window **20 Nov 11:12 pm – 27 Nov 11:12 pm NZDT**; UTC only in How it works. Collection **98.9%** (9,972/10,080); timetabled-route strict coverage **37.4%** (1,108,766/2,965,527); timetabled-route insufficient groups **82.5%** (33,349/40,443). Project-defined on time = **−60 to +300 seconds inclusive**: **59.9%** (674,324/1,125,142), including 1.5% S-route observations; AM **59.214%**, interpeak **62.836%**, PM **54.527%**, evening/night **63.070%**. Strict-event median delay **+17 seconds**; timetabled-route median of 6,865 visible groups' median headways **28.2 minutes**. Every figure says it describes only observed arrivals and may be biased. |
| Data files | Deterministic build from fixed gold (47,728 groups, reference SHA-256 `7ca12246…`), 169 verified event files and versioned GTFS. Initial home never loads 26.9 MB `metrics.json`. Built route index **12,180 B gzip**; 535 per-route JSON files, maximum **9,945 B gzip**, hard cap **100 KB each**. Four lazy stop index shards peak at **54,424 B gzip**. Measured first screen is **25,854 B gzip** excluding tiles, below the **500 KB** limit. Local nginx and cloud use identical generated files. |
| Spatial caveat | All 6,217 gold stops match archived GTFS coordinates, but only **218 of 535** gold route IDs match archived GTFS routes. Use GTFS stop order where present; otherwise label event-sequence order as *approximate*, never an official GTFS route shape. Unknown order gets its own section. |
| Libraries and map | Vendor **Leaflet 1.9.4**, **BSD 2-Clause**, locally for an optional lazy map (JS measured 42,434 B gzip; CSS 3,522 B). Charts use native SVG/HTML, no chart library or CDN. Optional `tile.openstreetmap.org` tiles require no key; follow [OSMF policy](https://operations.osmfoundation.org/policies/tiles/): visible “© OpenStreetMap contributors”, valid Referer, HTTP caching, no bulk prefetch. If tiles fail, stop lists still work. |
| Attribution and access | AT's [data-sources page](https://at.govt.nz/about-us/at-data-sources) and [GTFS page](https://at.govt.nz/about-us/at-data-sources/general-transit-feed-specification/) state **“This work is licensed under a Creative Commons Attribution 4.0 International License.”** The [API terms](https://dev-portal.at.govt.nz/api-terms-of-use) apply to Site web feeds too. Footer: **“Contains data sourced from Auckland Transport, licensed under CC BY 4.0. Calculations and visualisations are independent adaptations. Independent project, not affiliated with Auckland Transport.”** No AT branding. 375 px, keyboard, text labels with colour, and WCAG AA contrast are acceptance targets. |

**Wireframes (low fidelity; route chart slots are placeholders, not data):**

| | Desktop 1280 | Mobile 375 |
|---|---|---|
| Home | [screenshot](evidence/m3-wireframe-home-desktop.png) | [screenshot](evidence/m3-wireframe-home-mobile.png) |
| Route | [screenshot](evidence/m3-wireframe-route-desktop.png) | [screenshot](evidence/m3-wireframe-route-mobile.png) |

Both mobile browser renders measured 375 px viewport and 375 px page scroll
width. The route table scrolls within its own section. The on-time script
`scripts/m3_measure_on_time.py` now includes per-route punctuality for the
ranking. Its 54,368-byte local result has SHA-256
`1901e4183c7af8510ac6d543eb9e6608fd7b24cdfda1668dbf09787872889ffc`.
The shipped site summary is much smaller and does not expose per-route event
records on the first screen.

**Next gate, if approved:** implement locally; assert split total = 47,728,
all insufficient values absent, sampled route/stop parity, search hits,
keyboard/mobile usability and actual gzip budgets. Supply every page at
desktop/mobile and test results for PM **before** any S3/CloudFront upload.
