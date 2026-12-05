# Auckland Bus Reliability

A one-week, independently measured view of Auckland bus arrival punctuality,
built as a small data engineering product.

**[Explore the live report](https://d21ujit6e9qcqi.cloudfront.net/)**

![The measurement-week website, showing its headline finding and search](docs/evidence/public-home-hero.png)

## Three findings

- **59.1% on time:** 622,549 of 1,052,604 *confirmed* bus arrivals were between
  one minute early and five minutes late. This is this project's definition,
  not an Auckland Transport service measure.
- **36.35% coverage:** 1,052,604 of 2,895,407 scheduled bus stop visits in
  the archived timetable could be confirmed from the feed. The observed subset
  may be biased; the website hides delay and gap values when evidence is thin.
- **Early arrivals outnumbered late arrivals by 2.95 to 1 away from final
  stops:** 275,421 confirmed arrivals were more than one minute early versus
  93,421 more than five minutes late. Final stops were excluded from this
  comparison because timetable recovery time can affect their arrival times.

The fixed measurement window was **20 November 11:12 pm – 27 November 11:12 pm
2026 NZDT**. No ongoing collection is enabled.

## How it works

Minute snapshots were collected by AWS Lambda and stored in S3. An hourly event
processor kept only confirmed arrivals; the same core logic can feed a bounded
Databricks target or a local Spark/Delta target. The final fixed report was
computed locally and published as a static S3 + CloudFront website.

```mermaid
flowchart LR
    A[AT real-time feed] --> B[Lambda collection]
    B --> C[S3 snapshots]
    C --> D[Hourly confirmed-arrival events]
    D --> E[Databricks target]
    D --> F[Local Spark/Delta target]
    E --> G[Static report files]
    F --> G
    G --> H[S3 + CloudFront website]
```

The arrival rule excludes predictions: a stop counts only after the vehicle
has passed it or the reported arrival time precedes the source timestamp.
[Architecture and operating details](docs/architecture.md) explain the data
boundaries and the paused cloud workflow.

## Engineering evidence

- Moving arrival detection ahead of the analytical target cut row volume by
  about **92%**. The [measurement-week report](docs/measurement-week-report.md)
  records the comparison.
- All **169 hourly cloud event files** matched the local replay by SHA-256;
  the final tracker state also matched.
- Tagged AWS cost for the measurement week was approximately **US$0.07** when
  checked. Billing data is delayed and this is an observed estimate, not a
  forecast for continuous operation.
- When the Databricks Free Edition workspace returned `FEATURE_DISABLED`, the
  final report was computed using the local target from the verified event
  files. The cloud job did **not** produce or validate the final gold result.

## Limits

This is one observed week, not a live reliability score. Only about **36%** of
scheduled bus stop visits were confirmed; missing observations can bias the
headline result. First stops were rarely reported. Services with `S`-prefixed
source route IDs were absent from the archived timetable and are shown
separately, without a meaningful timetable coverage percentage. Train and
ferry results are reference views, not part of the bus headline.

## Run locally

The offline fixture needs no AT key, AWS account or Databricks account. With
Python 3.12, Docker Compose and the development dependencies installed:

```powershell
python -m pip install -e '.[dev]'
$env:AKLBUS_DATA_ROOT = 'D:\akl-bus-reliability'
New-Item -ItemType Directory -Force $env:AKLBUS_DATA_ROOT | Out-Null
./scripts/local_preflight.ps1 -DataRoot $env:AKLBUS_DATA_ROOT
python scripts/generate_local_fixture.py
docker compose run --rm pipeline
python -m scripts.verify_local_gold_hash
docker compose up -d web
```

Open `http://127.0.0.1:8081`, then stop it with `docker compose down`. The
[local runbook](docs/local-development.md) covers disk and memory checks and
the optional attended collector. The live site's static source is in `site/`.

## Repository guide

| Path | Purpose |
|---|---|
| `src/aklbus/core/` | Shared arrival, quality and metric rules |
| `collector/`, `publisher/`, `guardrail/` | AWS functions and stop controls |
| `pipelines/`, `resources/`, `databricks.yml` | Spark/Delta processing and Databricks bundle |
| `infra/` | Project-specific Terraform |
| `site/` | Static report and split public data files |
| `scripts/`, `tests/` | Fixture, replay, checks and tests |
| `docs/`, `adr/` | Architecture, decisions and work records |

`docs/` is a work record; some documents are in Chinese. They are preserved in
their original language and location. No credentials or private Terraform
values are needed for the offline fixture.

## Data, attribution and license

Transit data came from Auckland Transport GTFS and GTFS-Realtime and is
attributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Independent project, not affiliated with Auckland Transport. Map data ©
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

Original project code is [MIT licensed](LICENSE), © 2026 Yang Li. Vendored
fonts retain their SIL Open Font License files; Leaflet retains its BSD
2-Clause license in `site/vendor/`.
