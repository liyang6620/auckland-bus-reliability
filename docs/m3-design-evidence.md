# M3 design gate — Auckland Bus Reliability

> **Conditional approval update, 2026-12-03:** The original 37.7% coverage,
> 76.2% insufficient share and 35 candidate ranked routes below mixed 317
> S-prefixed services absent from the archived timetable with routes that
> have a timetable. These figures are retained below as design history only.
> Shipped homepage figures are **37.3885% (1,108,766/2,965,527)** and
> **82.4593% (33,349/40,443)** for the 218 timetabled routes. There are
> **11**, rather than 35, qualifying ranked routes. The remaining 317
> services have no calculable coverage and are excluded from both measures,
> map delay colouring and ranking. On-time remains **59.932%** from all
> 1,125,142 strict arrivals; 16,376 (1.4555%) come from those services.
> The timetabled visible-group median headway is now **28.2 min** (1,692 s;
> 6,865 groups). The approved fixed gold and its hash did not change.

**Decision requested:** approve the page structure, local-only build and source
policies below. This is a static redesign proposal. No Terraform, AWS resource,
live site, gold metric or collection setting changes are included at this gate.
The four wireframe PNGs in `docs/evidence/` are low-fidelity layouts, not a
working site. All proposed website copy is in English.

## 1. Reader journey and pages

In ten seconds the home screen states the seven-day window, what was measured,
the observed-only conclusion and its coverage caveat. A route/stop autocomplete
then opens a route or stop view. Navigation: **Overview → Routes → Stops → Map →
How it works**. The route view offers direction, four Auckland time periods,
labelled median/P90 delay, median/P90 headway and coverage charts, plus an
ordered stop table. The stop view compares passing routes and periods. The map
colours only evidence-sufficient groups and labels insufficient stops in grey;
clicking a marker opens a summary and stop view. Charts also have data tables
and explicit numbers, so colour is never the sole carrier of meaning. A
ranking is allowed only for routes with **at least 100 strict arrivals and
at least 50% eligible-stop coverage**, showing both counts and coverage beside
the result. The fixed gold has 35 routes meeting that candidate gate; punctual
ranking itself will use the event-derived route on-time counts. The How it
works page shows collector → hourly event compression → Databricks/local
targets → static website, the strict-observed rule, masking, quota interruption,
92.44% row reduction, 15/15 segment parity and approximately US$0.07
measurement-week AWS cost. No public Git remote exists, so no invented code
repository link will appear.

Design checkpoint screenshots (actual Edge render, full page):

| View | 1280 px | 375 px |
|---|---|---|
| Home | [desktop](evidence/m3-wireframe-home-desktop.png) | [mobile](evidence/m3-wireframe-home-mobile.png) |
| Route | [desktop](evidence/m3-wireframe-route-desktop.png) | [mobile](evidence/m3-wireframe-route-mobile.png) |

Browser measurements: both mobile layouts had 375 px viewport and **375 px
document scroll width**, without horizontal page overflow. The route table
itself scrolls horizontally inside its labelled section. Keyboard focus,
autocomplete, popup behaviour and WCAG AA contrast remain implementation
acceptance checks, not claims proved by these static wireframes.

## 2. Exact home facts and definitions

All figures refer to the **2026-11-20 10:12 to 2026-11-27 10:12 UTC** fixed
window. Headlines will carry plain-language text and denominators:

| Home statement | Exact source figure | Reader explanation |
|---|---|---|
| Collection availability **98.9%** | 9,972 raw objects / 10,080 planned one-minute slots | Successful writes are an object-count proxy, not a count of uniquely missing minutes. |
| Confirmed stop coverage **37.7%** | 1,125,142 strict arrivals / 2,981,904 eligible stop visits | Most scheduled stop visits could not be confirmed; the observed subset may be biased. |
| On time **59.9%** | 674,324 / 1,125,142 strict arrivals | Project definition: arrival delay **−60 to +300 seconds inclusive**. This differs from AT's official service-level punctuality definition. |
| Insufficient groups **76.2%** | 36,346 / 47,728 groups | Delay/headway values are hidden for coverage <50% or fewer than two strict arrivals. |
| Median observed delay **+17 seconds** | Event median over 1,125,142 strict arrivals | Describes confirmed arrivals only. Event P90 is +287 seconds. |
| Typical gap **26.0 minutes** | Median of 7,260 visible groups' median headways: 1,560.75 seconds | This is a median of group medians, not an event-weighted network headway. |

On-time by Auckland local period, each with its strict-arrival denominator:
**AM peak 59.214%** (122,819/207,416), **Interpeak 62.836%**
(247,608/394,055), **PM peak 54.527%** (168,385/308,813), and
**Evening/overnight 63.070%** (135,512/214,858). The delay histogram uses
the same strict set; its six mutually exclusive bins total 1,125,142.
The on-time calculation is deterministic in `scripts/m3_measure_on_time.py`;
its revised 54,368-byte JSON result (with per-route ranking counts) is kept
in git-ignored D-drive data and has SHA-256
`1901e4183c7af8510ac6d543eb9e6608fd7b24cdfda1668dbf09787872889ffc`.
The fixed gold reference is 47,728 groups with normalized SHA-256
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`.
These M3 aggregates do **not** change the gold definition.

## 3. Static data layout and transfer budget

Build locally and deterministically from the fixed 26,892,248-byte gold JSON,
the verified 169 compressed event files and versioned static GTFS. Emit a
manifest with source hashes, output hashes, sizes and the fixed window. The
local nginx target and S3/CloudFront target read the same generated `site/data/`
directory. No API call or external CDN is required at runtime except optional
map tiles. Initial page code fetches `summary.json` and `route-index.json`; no first-load
fetch of the full `metrics.json`.

| File class | Load trigger | Measured/proposed gzip budget |
|---|---|---:|
| HTML + site CSS + first-load JS | Navigation | ≤80 KB combined target |
| `summary.json` (headline, periods, daily coverage, delay bins, provenance) | Home | ≤10 KB target; on-time input alone is 1,075 B raw |
| Route search index | Search focus | ~2 KB measured for 218 archived GTFS routes; all 535 gold route IDs will be included |
| Stop search index shards | Search typing | 7,036 GTFS stops; measured full stop+route index **127,635 B gzip**, so deterministically split shards below 80 KB |
| `routes/<id>.json` | Selected route or linked stop | **535 files**; measured maximum **12,630 B gzip** with all fixed-gold fields, below the 100 KB hard cap |
| Stop/map coordinate shards | Stop/map view | 6,217/6,217 gold stops match archived GTFS coordinates; split by deterministic geographic/prefix shards below 80 KB; lazy load map |
| Fixed gold source | Build time only | 26,892,248 B raw, never requested by the new home page |

The implementation build must **fail** if any route file exceeds 100 KB
gzip or the measured first screen exceeds **500 KB gzip** excluding map tiles.
Targets above leave ample room but are not final measured shipped sizes.
Search will match route short/long names, stop names and platform codes, with
keyboard-operable suggestions. Every split route file retains gold group
identity and sample/coverage values. Insufficient groups retain status and
counts but have **no four delay/headway values** in any public file. Tests
will check 47,728 split groups, masking, sampled parity and search hits.

**GTFS boundary:** the archived `gtfs.zip` has 218 route IDs; fixed gold
has 535, while its 6,217 stop IDs all have GTFS coordinates. For the 218
matching routes, derive stop order from versioned GTFS `trips.txt` and
`stop_times.txt`, choosing a deterministic representative trip per direction.
For the other 317, derive an explicitly labelled **approximate stop order**
from the verified event files' trip/stop sequences; no invented GTFS path or
line geometry. The layout will allow multiple trip patterns and label the
representative pattern. If a stop cannot be reliably ordered, place it in an
“Order not established” section. The ranking and map must not imply that all
535 route shapes were obtained from static GTFS.

## 4. Licensing, tiles and accessibility

AT's [data-sources page](https://at.govt.nz/about-us/at-data-sources) currently
says, **“The data we release is free to use by developers, researchers and
open data enthusiasts and is licensed under a Creative Commons licence”**
and **“This work is licensed under a Creative Commons Attribution 4.0
International License.”** The [GTFS page](https://at.govt.nz/about-us/at-data-sources/general-transit-feed-specification/)
repeats the CC BY 4.0 sentence. The [developer portal API terms](https://dev-portal.at.govt.nz/api-terms-of-use)
say, **“These terms apply to the entire contents of the Site and to any web
feeds produced by the Site.”** Checked 2026-12-03. Website footer wording:
**“Contains data sourced from Auckland Transport, licensed under CC BY 4.0.
Calculations and visualisations are independent adaptations. Independent
project, not affiliated with Auckland Transport.”** Link the source and
[licence](https://creativecommons.org/licenses/by/4.0/) there; describe
changes (confirmed-event filtering, aggregation and visualisation). No AT
logo, branding palette or claim of official punctuality.

Map: vendor **Leaflet 1.9.4** (BSD 2-Clause) locally under `site/vendor/`,
including its licence; measured upstream JS 147,552 B raw / 42,434 B gzip
and CSS 14,806 B raw / 3,522 B gzip. Load it only on map demand. Charts use
native browser SVG and semantic HTML tables, so there is **no chart library
or chart-library licence** and no external chart CDN. Optional tiles use
`https://tile.openstreetmap.org/{z}/{x}/{y}.png`, without key or registration.
The [OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/)
allows ordinary interactive use subject to visible **© OpenStreetMap
contributors** attribution, valid browser Referer, normal HTTP caching,
no bulk download/prefetch and no forced no-cache; it offers no SLA.
The implementation will lazy-load a bounded viewport, respect the tile
cache headers, keep attribution visible and show the same searchable list
if tiles fail. A usage-policy change or sustained high traffic would require
review rather than silently shifting to a paid provider.

Accessibility target: 375 px usable, visible keyboard focus, labelled form
controls, Escape/arrow-key autocomplete, text equivalents for map markers and
charts, status words alongside colour and WCAG AA contrast. The design uses
its own restrained neutral palette, not AT branding. Test in browser at
desktop 1280 and mobile 375 before the second approval gate.

## 5. Gate and subsequent acceptance

After this design is approved: vendor the fixed map library and its licence,
implement deterministic data build and static pages locally, run completeness,
masking, parity, search, viewport, keyboard and transfer-size tests. Supply
desktop/mobile full-page screenshots for every page plus measured file sizes
and results at the **publication gate**. No S3/CloudFront upload before PM
approves that second gate. A Terraform change, if unexpectedly needed, gets
its own real plan and approval first.
