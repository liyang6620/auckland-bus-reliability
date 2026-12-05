# Stage 2: hourly arrival events before Databricks

Status: **local design and tests only; no stage 2 AWS apply or Databricks bundle
deployment**. PM review is required before either deployment. The legacy prod
Databricks job remains paused. The 22 legacy Volume archives and existing tables
remain untouched.

## Flow and source-hour contract

The collector continues writing one gzipped combined feed per minute. The
hourly publisher reads completed UTC hours in order and calls the
shared `ObservedArrivalTracker` for each snapshot in timestamp order. It never
holds a full hour of protobuf snapshots in memory. One invocation may commit
several hours. Before starting another, it reserves at least 150 seconds or
the longest completed hour plus 60 seconds, whichever is larger, for remaining
Lambda work and publication. The feed's trip ID is
augmented with route and direction from a versioned GTFS mapping packaged
with the Lambda. The event file contains high-confidence elapsed-time
arrivals, medium-confidence passed-stop evidence, and deduplicated candidate
eligibility records. The latter preserves coverage denominators without
sending full predictions to Databricks.
S3 listing starts at the next source-hour prefix after the cursor, so a
normal hourly invocation lists only newly completed objects rather than
rescanning the full 45-day retention window.

The backup audit found 19 of 9,972 snapshots with a feed header 2–5 seconds
before their capture-hour partition; none exceeded 120 seconds. The reducer
now permits at most 120 seconds of source timestamp skew at an hour boundary
and still rejects a genuinely wrong hour. This was found and fixed during
the seven-day replay, before any cloud deployment.

The tracker checkpoint is stored under a Project B state prefix in the raw
S3 bucket. It contains active stop predictions, GTFS version, and compact
observed identity keys; the event file holds the full arrival rows. The
checkpoint is written only after a verified Files API upload. The source-hour
cursor advances last. Retrying the same hour compares the deterministic event
file digest before advancing. The fresh event cursor starts at
`CUTOVER_REQUIRED`; deployment must explicitly set `seed-at:2026112010`
to include the measurement week's first UTC hour without requiring a previous
tracker checkpoint. After that hour commits, the cursor becomes its ordinary
hour value. This prevents accidental replay from the oldest retained object.
The previous raw-archive cursor remains untouched.

The backlog unit test models 30 completed hours and a 300-second Lambda
budget. It drains them across several invocations in ascending hour order,
then compares the chained per-hour result with the sequential reference and
confirms an empty final queue. The actual per-hour upload/checkpoint/cursor
ordering remains covered by the publisher failure tests. Cloud catch-up speed
and peak memory are pending deployment acceptance.

Databricks bronze Auto Loader reads compact files with `availableNow` and a
26-file hard cap per daily run. A small registry prevents a source hour from
being committed twice. Silver parses the event rows and merges by trip,
service day and stop sequence. The tracker no longer runs there. Lakeflow
expectations retain the identity, direction, sequence and high-confidence
quality rules. Gold uses shared core `calculate_gold`, joins versioned static
GTFS eligibility and display names, and publishes an atomic Volume JSON
export. Bronze and silver retain full history. The public gold table covers
the latest **rolling seven days**, ending after the newest completed source
hour. Fixed report mode covers 2026-11-20 10:12 through 2026-11-27 10:12 UTC.
The seven-day job spools deduplicated eligibility and arrivals into temporary
SQLite on the cloud driver, then iterates one route/direction/stop/period
group at a time and writes gold in 5,000-row batches. The export task streams
the public JSON, then atomically writes a small version manifest. The hourly
publisher reads the manifest and downloads the full export only when its
version changes; S3/CloudFront receives deterministic gzip JSON. Static GTFS
eligibility and all observed evidence
enter the coverage denominator; only strict high-confidence arrivals
contribute delay and headway values. Groups with coverage below 50% or fewer
than two strict observations display `insufficient observed data` and no
metric value. Seven-day cloud runtime and temporary disk usage are **unverified**;
the first run must measure them under the 900-second hard timeout.

The proposed prod bundle has five tasks, daily UTC 00:20 cron, 900-second job
timeout, one concurrent run and `PAUSED` until PM authorizes deployment. The
existing website, collector and shutdown schedules are unchanged. Project B
cloud work is restricted to us-east-2; the existing billing alert remains in
us-east-1. No other project or region is referenced.

## Local acceptance from the backed-up data

The selected twelve hours are UTC 2026-11-21 18:00 through 2026-11-22
05:59, corresponding roughly to 07:00–18:59 in Auckland, including morning
and afternoon peaks. Both paths used the same versioned GTFS mapping and
static eligibility files. The old path decoded all raw snapshots directly;
the new path resumed its compact tracker state every hour and read its own
event files. The normalized gold hashes were identical:

`bf323c9eb1938703e2f22c8cefb18575f19aabafe673e7ec25cacda534b190fd`

Both produced 26,956 gold groups. No differing rows were found. The existing
synthetic `scripts/e2e_replay.py` hash also still matches across adapters.
The production event-window adapter also reproduced the 26,956-group hash
from the saved twelve event files. This check caught an early cloud gold draft
that omitted medium-confidence evidence from the coverage denominator and
lost 241 groups; that draft was corrected before deployment.

| Measure, twelve hours | Old raw path | New event path |
|---|---:|---:|
| Decoded stop updates / transferred event rows | 8,572,726 | 644,314 |
| Compressed input / event files | 238,036,310 B | 12,473,216 B |
| Reduction | — | 92.48% fewer rows; 94.76% fewer compressed bytes |
| Strict high-confidence arrivals | 96,412 | 96,412 |

The event row count includes medium-confidence evidence and eligibility
candidates. The measured local event reducer took at most 15.891 seconds for
one hour in the twelve-hour replay. A separate six-hour chain with a fresh
process and a persisted checkpoint each hour reached 10.156 seconds and
119.9 MiB peak working set in its sixth hour. These are local measurements,
not Lambda measurements; the AWS 300-second and proposed 1,024-MiB limits have
measured local margin, but network upload, cold start and a longer tracker
history remain unverified in Lambda.

One real peak hour also ran in Docker Compose with Spark driver memory
1,792 MiB and container limit 2,304 MiB. Structured Streaming
`availableNow` wrote 51,016 bronze event rows, 18,903 silver arrival rows
and 8,813 gold groups to local Delta tables. The local website returned HTTP
200. All 8,813 groups had route and stop names; 7,695 insufficient groups had
both delay and headway values masked. The test container and web service were
stopped afterward. After the shared gold adapter was added, the same hour was
rerun in a fresh D-drive Compose target: 8,813 gold groups, a 4,874,616-byte
website export, and HTTP 200 from the local website. C-drive free space was
above 60 GiB; all test data and caches were bound to D. The 12-hour hash
compares the two core paths; the Docker Delta test used one hour to stay
within local memory limits.

The revised local Compose target was run from a clean D-drive folder with one
real hour and then incrementally with a second real hour. The second run
processed only the new source file (53,812 bronze rows and 19,886 silver
rows). Its seven-day rolling export had 35,492 groups, HTTP 200, and no
unmasked delay or headway values in insufficient groups. The rolling window
included static schedule eligibility for the full seven days, so most groups
were insufficient with only two source hours. The second materialization took
49.59 seconds locally. The 19,732,147-byte JSON compressed to 427,375 bytes
in a local gzip probe. Docker services were stopped after verification.

The complete fixed measurement week was then replayed from the D-drive backup
in fifteen bounded segments (fourteen 12-hour segments and the final boundary
hour). Every segment produced the same normalized gold hash through the old
raw-snapshot path and the new compact-event path: **15/15 matched**. Across
the 169 touched UTC source-hour partitions, the old path decoded 98,938,542
stop updates; the new path emitted 7,476,842 event and eligibility rows, a
**92.44% row reduction**. The fixed report window remains exactly 168 hours;
the extra touched source-hour partition supplies the 10:12 boundary. Segment
hashes are per-segment checks, not a single full-window old-path hash.

The disk-backed adapter also materialized the full fixed window twice from
those event files. Both runs yielded **47,728 gold groups** with SHA-256
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`.
Local wall times were **285.6 and 268.6 seconds**. The second run's actual
Python child process peaked at **348.1 MiB working set**; the SQLite database
and write-ahead log together peaked at **2,266 MiB on D** and were removed
after completion. These measurements establish bounded local memory, but do
not prove the five-task Databricks job will finish within its 900-second
cloud limit. That remains **unverified** until the supervised deployment run.

Sampling every two minutes over the same twelve hours yielded only 57,128
strict arrivals versus 96,412 at the approved one-minute cadence, a 40.75%
loss. This supports keeping the 60-second collector schedule.

## Daily compute target

The daily event payload extrapolates to roughly 1.29 million event and
eligibility rows, versus roughly 17.1 million prediction rows in the old
path. With 24 files, `maxFilesPerTrigger=6` gives approximately four
microbatches. Gold now reads the bounded seven-day event window; its cost
cannot be inferred from the one-hour Compose run. The previous six-to-ten
minute estimate is withdrawn. The first supervised cloud run must measure
each task, temporary disk use, and total duration. The job has a 900-second
hard timeout and remains paused until PM approves deployment. If it cannot
finish within the limit, choices for PM are: (1) daily compact group shards
with a seven-day merge, preserving exact arrival values and headway boundaries;
(2) a fixed report assembled from per-day segments; or (3) a larger bounded
batch outside Databricks. No alternate is deployed without new approval.

## AWS monthly cost and the US$0.60 gate

The revised model keeps **45-day raw retention** and uses a **1,024-MiB**
publisher. For a continuously operating 30-day month it assumes 43,200
collector and 720 publisher invocations, the measured 2.638-second mean AT
response time, an **unverified** 30-second cloud publisher mean, the measured
19.84 MB/hour of compressed raw data, 1 KiB of logs per invocation, and the
published list prices used in M0. Catch-up invocations during cutover add
usage and require a separate reconciliation. A 1,024-MiB Lambda receives
more CPU than the earlier 256-MiB draft; the 300-second timeout is unchanged.

Only long-term allowances where Project B uses under 10% of the stated quota
are credited: Lambda compute and requests (about 35,845 GB-seconds and 43,920
requests, both under 10% of monthly allowances), CloudFront, and the modeled
about 1.35 GB Files API egress (hourly compact events plus one full gold
download per day) under AWS's 100-GB monthly allowance. The 10,000 modeled
monthly CloudFront downloads of a roughly 0.43-MB gzip object transfer about
4.3 GB, under 10% of CloudFront's long-term monthly allowance. The allowances
are shared across the account and the actual bill must be monitored. S3,
Scheduler, and CloudWatch logs are fully charged.

| Service / item | List price, no allowances | Conditional estimate |
|---|---:|---:|
| Collector Lambda compute | US$0.237 | US$0.000 |
| Publisher Lambda compute, 1,024 MiB | US$0.360 | US$0.000 |
| Lambda requests | US$0.009 | US$0.000 |
| EventBridge Scheduler | US$0.044 | US$0.044 |
| Raw S3 storage, 45 days | US$0.493 | US$0.493 |
| Tracker state S3 storage | US$0.021 | US$0.021 |
| Raw and tracker S3 PUT | US$0.220 | US$0.220 |
| Raw S3 GET | US$0.017 | US$0.017 |
| S3 LIST | US$0.004 | US$0.004 |
| CloudWatch log ingestion | US$0.022 | US$0.022 |
| Site S3 | US$0.006 | US$0.006 |
| Files API transfer, 1.35 GB | US$0.122 | US$0.000 |
| CloudFront gzip transfer and requests | US$0.380 | US$0.000 |
| **Total** | **US$1.935** | **US$0.827** |
| **With 10% contingency** | **US$2.129** | **US$0.910** |

The tagged measurement-week bill observed by the owner was **US$0.07**;
that partial week is not a 45-day steady-state monthly forecast. With the
required 45-day retention, the conditional monthly estimate plus contingency
**exceeds the US$0.60 gate by US$0.310**. Thus continuous long-term
collection cannot be approved under that cost gate without a separate change.
For comparison only, a later **14-day** retention proposal would bring the
conditional estimate to about US$0.473, or **US$0.520 with contingency**;
it is not part of this plan and requires its own PM approval after the new
flow has processed and passed measurement-week acceptance. The US$1 Budget
Action remains the emergency backstop; billing delay prevents precise cutoff.

## Reviewable cloud changes, not deployed

A fresh restricted-role Terraform plan, stored only in git-ignored `tmp/`, is
**1 add / 2 change / 0 destroy**:

- Add a Project B event-cursor SSM Standard parameter, initially blocked at
  `CUTOVER_REQUIRED`.
- Update only the Project B publisher Lambda package and environment; memory
  changes from 512 to 1,024 MiB and timeout remains 300 seconds.
- Update only the Project B publisher role policy so it may write tracker
  checkpoints under the Project B raw state prefix and read/write the new
  cursor.

The raw lifecycle rule remains at **45 days with its current name**. Neither
Scheduler changes nor other infrastructure changes are in this plan. A future
14-day rule and name change would be a separately reviewed plan.

The bundle draft switches to the daily event pipeline described above. Its
local YAML parses and records five tasks, daily cron, pause status and limits.
The job parameter `gold_window_mode` defaults to `rolling`; a supervised
manual run can override it with `fixed` to produce the exact measurement-week
report window. The old prod job stays paused during this review.
`databricks bundle validate -t prod` could not authenticate in this local
environment, so remote bundle validation and deployment are **unverified**.
The Databricks Free Edition job runtime, first cloud memory measurement,
cutover cursor selection, and removal of old Volume landing archives require
separate deployment acceptance. Until then, the old prod job remains paused
and the new AWS and Databricks code remains local only.
