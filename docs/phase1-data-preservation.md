# Stage 1 data preservation and approval gate

Status on 2026-11-29 NZDT: raw backup complete; Databricks prod legacy job
paused; the PM-approved 45-day S3 lifecycle change has been applied and
verified. Stage 2 local implementation can begin.

## Raw backup

The Project B restricted role listed the raw objects for 2026-11-20 through
2026-11-27 UTC. The source contains **9,972 objects** and **2,957,605,174
compressed bytes**. D-drive free space exceeded twice that size before the
download. The objects were synced into the git-ignored D-drive project folder
`data/raw-backup-20261120-27/`. Counts and byte totals match S3 for every
UTC day and every UTC hour. No source object was deleted or modified.

| UTC day | Objects | Compressed bytes |
|---|---:|---:|
| 2026-11-20 | 830 | 175,356,398 |
| 2026-11-21 | 1,440 | 349,012,515 |
| 2026-11-22 | 1,440 | 387,472,745 |
| 2026-11-23 | 1,440 | 451,837,732 |
| 2026-11-24 | 1,439 | 464,134,234 |
| 2026-11-25 | 1,331 | 408,675,822 |
| 2026-11-26 | 1,440 | 470,817,106 |
| 2026-11-27 | 612 | 250,298,622 |

The daily shadow-cost reconciliation, using the existing model, is recorded in
`docs/measurement-week.md`.

## Real Terraform plan for PM approval

Generated using short-lived credentials from the Codex in-app browser and the
Project B restricted deployer role. Plan: **0 add / 1 change / 0 destroy**.
Only `aws_s3_bucket_lifecycle_configuration.raw` changes: its expiration is
**10 to 45 days**. The rule ID, status and filter are unchanged. The plan is
stored only in git-ignored `tmp/`; no apply has occurred.

With collection stopped, retaining the current 2.96 GB for the extra 35 days
has a list-price storage sensitivity of about **US$0.08**, before free-tier
allowances and actual lifecycle timing. This is an estimate, not a bill.

PM approved this exact plan. A fresh restricted-role plan was again **0 add /
1 change / 0 destroy**, with only expiration changing from 10 to 45 days.
The apply completed with **0 added / 1 changed / 0 destroyed**. A read-only
`GetBucketLifecycleConfiguration` call returned `Enabled` and **45 days**.
The existing rule ID containing `ten-days` was intentionally retained for
this apply. Its rename is deferred to stage 2 infrastructure work.

**2026-12-02 follow-up:** with the restricted Project B role, a read-only
`ListObjectsV2` request against the 2026-11-20 UTC raw prefix returned an
object. This confirms that at least one November 20 raw object still existed
on the scheduled check date. The request did not modify any object or the
lifecycle rule.

## Stage 2 local checkpoint: hourly event reduction

The local adapter now reuses `ObservedArrivalTracker` while reading one raw
protobuf snapshot at a time. It streams observed arrivals to a compressed
event file and deduplicates eligibility candidates in a temporary SQLite file.
The publisher draft stores a tracker checkpoint per source hour in Project B
S3 and advances the cursor only after the event file and state are written.
No stage 2 cloud change has been deployed.

A single backed-up morning-peak hour with 60 snapshots contained 764,448
decoded stop updates. The first local reducer revision was profiled at 8.281
seconds; later revisions changed candidate identity and compacted the tracker
checkpoint, so the twelve-hour replay below supersedes its size figures.
The local profile is not an AWS Lambda duration or memory measurement.

The 2.96-GB raw backup was later moved, without changing its bytes or 9,972
files, from `work/` into the project's git-ignored `data/` directory on D.
This keeps `work/` and `tmp/` together below 1 GiB while preserving the
full backup for stage 2 replay.
