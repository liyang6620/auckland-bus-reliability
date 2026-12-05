# ADR 0004: Dual AWS/Databricks and local deployment targets

- Status: Accepted after Checkpoint A
- Date: 2026-11-15
- Scope: M1 architecture and acceptance

## Context

The owner requires the complete product to run both on the production
AWS/Databricks path and on one Windows workstation without an AWS or Databricks
account. The local target is an acceptance and replay environment, not a substitute
for unattended production collection. It must stay within tight memory and disk
limits and must not create a second continuous AT poller.

ADR 0003 already records the primary reliability metrics. The dual-target decision
therefore uses number 0004 rather than overwriting that accepted metric history.

## Decision

Maintain one cloud-independent Python core under `src/aklbus/core`. It owns:

- GTFS-Realtime decoding and bronze/silver/gold record contracts;
- the strict observed-arrival state machine;
- delay, headway, coverage, and data-quality calculations;
- deterministic normalization and hashing used by replay tests.

The core must not import `boto3`, any Databricks SDK, or `dbutils`. Adapters under
`src/aklbus/adapters` own storage, scheduling, Files API, Spark/Delta, and publishing.
`AKLBUS_ENV=local|aws` selects composition at the application boundary; it must not
fork the metric definitions or table schemas.

The production target remains Lambda + EventBridge Scheduler -> S3 -> hourly Files
API upload -> UC Volume -> Auto Loader `availableNow` -> bronze/silver/gold -> S3 and
CloudFront. Long-running collection occurs only here, after the cost tag, US$1 Budget,
and both shutdown layers have been created and rehearsed.

The local target uses Docker Compose:

- an APScheduler collector in a disabled-by-default `collector` profile;
- D-drive bind mounts for raw data, Delta tables, checkpoints, and dependency caches;
- open-source Spark and Delta Lake with Structured Streaming `availableNow`;
- the same core quality rules and bronze/silver/gold contracts;
- nginx bound only to `127.0.0.1` for the static site.

The local collector is started manually only while the owner is watching, runs for at
most two hours, has no restart/autostart policy, does not inhibit sleep, and creates no
Windows scheduled task. AWS and local collectors together must remain under the AT
35,000-request weekly quota. Only one target may publish the public site at a time.

Spark driver memory is capped at 2 GB and the sum of Compose container memory limits is
at most 3 GB. The Compose preflight fails if C-drive free space is below 20 GB or if
required data/cache paths are not on D. Slower, smaller batches are preferred to a
memory increase.

`scripts/e2e_replay.py` replays one immutable fixture through the local adapter and the
AWS/Databricks-compatible adapter boundary without external services. It normalizes
gold rows by contract-defined column order, null representation, numeric precision,
and deterministic sort order; both SHA-256 hashes must match. CI runs this local replay,
unit tests, linting, and the forbidden-import check. CI does not contact AT, AWS, or
Databricks.

## Consequences

- Metric behavior is testable without cloud accounts, and local acceptance precedes
  each cloud deployment check.
- Cloud SDKs and runtime globals are isolated, making accidental local/cloud coupling a
  CI failure.
- Compose uses more setup than a pure Python replay, but proves the actual Spark/Delta
  and website path under the workstation limits.
- Replay equality covers normalized business output, not byte-for-byte Delta or object
  layout equality.
- The local collector remains an explicit, supervised diagnostic tool; it is never an
  availability or disaster-recovery collector.

## Acceptance gates

Before the first `terraform apply`, provide the project manager with the local end-to-end
screenshot, replay hashes, Terraform plan summary, resource/region/tag inventory,
monthly cost estimate, and AWS identity type. Every apply or destroy must have a fresh
plan summary. No apply is authorized by this ADR.
