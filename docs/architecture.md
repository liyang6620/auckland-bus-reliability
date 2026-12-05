# Architecture and operating notes

This document holds the implementation and operating detail behind the
[portfolio README](../README.md). The public fixed report represents one
measurement week, not a continuously refreshed service.

## Data path

The collector sampled the AT GTFS-Realtime feed every 60 seconds during the
measurement week. Raw protobuf snapshots went to a Project B S3 bucket.
The redesigned hourly publisher processed snapshots in source order with the
shared `ObservedArrivalTracker`, wrote compressed confirmed-arrival event files
through the Databricks Files API, and persisted its checkpoint and cursor so
retries could resume by source hour. The analytical targets share core rules
for silver quality checks and gold route × direction × stop × period metrics.

The planned cloud target uses AWS Lambda/S3, UC Volume, a bounded Databricks
job and a static website. It was paused when Databricks Free Edition returned
`FEATURE_DISABLED`. The final fixed-window result came from the local target
using 169 verified hourly event files. It has 47,728 groups; insufficient
groups omit published delay and gap values. The site's public data files are
split by route and use one fixed gold result. See the
[measurement-week report](measurement-week-report.md) for the provenance,
hashes, interruption timeline and limitations.

## Local acceptance target

The local target is a bounded, attended environment: snapshots on D drive,
Spark/Delta `availableNow` processing and nginx on `127.0.0.1:8081`. It is not
a continuous collector. The pipeline driver uses 1792 MiB and the container
has a 2304 MiB limit; the collector profile is opt-in and has no restart
policy. Run `scripts/local_preflight.ps1` before building images, and confirm
Docker Desktop stores its disk image and build cache on D. Full instructions
are in [local-development.md](local-development.md).

## Checks

```powershell
python -m pytest --cov=aklbus.core --cov-fail-under=80
python -m ruff check collector guardrail pipelines publisher scripts src tests
python scripts/check_core_boundaries.py
python scripts/check_sensitive_literals.py
python scripts/e2e_replay.py
docker compose config --no-interpolate --quiet
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
```

CI uses an offline fixture, read-only repository permissions and no cloud
credentials. Pull requests from forks use the `pull_request` event, not a
privileged target event. The optional live collector requires an AT key in
ignored local configuration; it is not part of CI.

## Current state and possible restart

Collection stopped at the approved end of the measurement week. The website
remains online, while the Databricks production job is paused. The AT key is
stored only in ignored local `.env` and a Project B SSM SecureString. The
approved old raw Volume archives were removed; verified event files, export
and tracker state were retained.

A future restart requires separate approval: verify AT subscription and
Databricks compute; repeat event-file and gold parity checks; review a fresh
Terraform plan, the two-layer stop guardrail and a small attended trial. The
proposed daily Databricks job is bounded; it should not be assumed to run in
Free Edition without verification. With the currently configured 45-day raw
retention, the documented long-term model is about US$0.827/month, or
US$0.910 with a 10% margin. A proposed 14-day retention would be about
US$0.473/month, or US$0.520 with margin under the documented shared free
allowance assumptions. The shorter retention and publisher reserved
concurrency remain optional and disabled; neither estimate is a measured
future bill. See [the approval record](measurement-week-approvals.md).
