# Measurement week operations log

All timestamps use Pacific/Auckland unless marked UTC. AWS billing data is delayed, so
the daily cost reconciliation and the US$0.60 operational threshold cannot stop spend
at an exact real-time amount. The US$1 Budget remains a delayed last-resort guardrail.

## Approved run

- Start: 2026-11-20 23:12 NZDT
- Planned end: 2026-11-27 23:12 NZDT
- Collection: one AT Combined Feed request every 60 seconds
- Databricks processing after the SQL-free repair: one `bronze -> silver -> gold ->
  Volume JSON export` run at UTC 00:20, 06:20, 12:20, and 18:20. Auto Loader
  `availableNow` processes the accumulated hourly archives.
- Operational stop: disable both schedules if actual or projected Project-B spend
  reaches US$0.60, tag coverage is incomplete, or reconciliation is unexplained
- AT allowance: 35,000 requests/week; planned collector calls are about 10,080
- Cloud stop: both EventBridge Scheduler resources have a Terraform-managed `end_date`
  of 2026-11-27 10:12 UTC (23:12 NZDT). Collection and hourly publishing therefore
  stop in AWS without depending on the owner's computer, Codex, or a local automation.
  EventBridge may continue to report the control-plane state as `ENABLED` after that
  date; `end_date` prevents all later invocations and is the approved automatic-stop
  mechanism.
- The local monitoring automation is best effort only. Whenever it next runs, it uses
  historical Cost Explorer, S3, and Databricks records to backfill every
  missing day since the last complete entry. Offline days are not monitoring failures.
- No keep-awake, sleep prevention, startup task, or local OS scheduler is used.

## Start gate and baseline

Both owner email subscriptions were verified through the AWS API as confirmed before
the enable plan was generated. The restricted-role Terraform plan was **0 add / 2
change / 0 destroy** and contained only:

- collector schedule: `DISABLED -> ENABLED`;
- publisher schedule: `DISABLED -> ENABLED`.

Apply completed with the same totals. Both live schedules were then verified as
`ENABLED`. The first eight raw objects arrived between 23:12 and 23:19, totaling
1,585,828 compressed bytes, confirming that collection had started.

## Daily record

Collector availability is measured without CloudWatch permissions. For each completed
UTC date, availability is `raw S3 objects / 1,440`; missing minutes are collection
failures. Object count is also the AT-call success count because the collector writes
exactly one immutable raw object after each successful response. Partial UTC dates are
labelled partial and are not presented as full-day availability. Runtime p95 is
**4.442 s from the M0 supervised measurement and was not remeasured in the cloud**.
No IAM expansion is required or planned for these measurements.

| Day | Tagged actual / forecast | Shadow cost | Raw objects / bytes and availability | Volume raw | Runtime p95 | AT calls | Databricks runs / quota rejection | Notes |
|---|---|---|---|---|---|---|---|---|
| 2026-11-20 UTC (start boundary) | US$0.00494213 estimated; official project forecast unavailable | US$0.005871 model | 830 / 175,356,398 B; 57.639% of 1,440, including pre-start minutes | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 830 successful calls | Quota rejection on 11-21; none attributed to this UTC date | Collection began at 10:12 UTC; ratio is not post-start failure rate |
| 2026-11-21 UTC | US$0.00889037 estimated; official project forecast unavailable | US$0.010355 model | 1,440 / 349,012,515 B; 100% | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 1,440 successful calls | Compute unavailable; no scheduled job completed | Final S3 count replaces earlier partial checkpoint |
| 2026-11-22 UTC | US$0.00967220 estimated; official project forecast unavailable | US$0.010652 model | 1,440 / 387,472,745 B; 100% | 47 archives / 688,226,948 B at 23:19 NZDT checkpoint; later cleaned by bronze | M0 p95 4.442 s; not cloud measured | 1,440 successful calls | Compute resumed by 23:39 NZDT; see recovery record | Final S3 count |
| 2026-11-23 UTC | US$0.01 in Cost Explorer UI, rounded; official project forecast unavailable | US$0.010999 model | 1,440 / 451,837,732 B; 100% by object-count proxy | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 1,440 successful object writes | See run history below | S3 API count and compressed bytes verified 2026-11-29 |
| 2026-11-24 UTC | US$0.01 in Cost Explorer UI, rounded; official project forecast unavailable | US$0.011348 model | 1,439 / 464,134,234 B; 99.931% by object-count proxy | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 1,439 successful object writes | See run history below | One net object below 1,440 |
| 2026-11-25 UTC | US$0.01 in Cost Explorer UI, rounded; official project forecast unavailable | US$0.010915 model | 1,331 / 408,675,822 B; 92.431% by object-count proxy | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 1,331 successful object writes | Four completed scheduled runs; see below | Main collection gap is UTC 03:00–05:59 |
| 2026-11-26 UTC | US$0.01 in Cost Explorer UI, rounded; official project forecast unavailable | US$0.012029 model | 1,440 / 470,817,106 B; 100% by object-count proxy | Historical landing count unavailable | M0 p95 4.442 s; not cloud measured | 1,440 successful object writes | Three completed runs through UTC 12:20; later slots have no run records | No collector deficit by object-count proxy |
| 2026-11-27 UTC (stop boundary) | US$0.01 in Cost Explorer UI, rounded; official project forecast unavailable | US$0.006498 model | 612 / 250,298,622 B; 42.5% of 1,440, including planned post-stop hours | Final landing backlog pending compute recovery | M0 p95 4.442 s; not cloud measured | 612 successful object writes | No new Databricks run record | 612 objects in the 612 planned minutes before 10:12 UTC; no later hour directory |

The daily **shadow** figures are independently modelled, not AWS invoices. For each
day they include conservative S3 PUT and GET charges (US$0.005 and US$0.0004 per
1,000 raw objects), EventBridge list-rate sensitivity (US$0.001 per 1,000
invocations), 1 KiB of logs per invocation at US$0.50/GB, and end-of-day raw
storage at US$0.023/GB-month. The Lambda and transfer line is zero only under
the previously documented free-tier assumptions. The full-day 11-21/11-22
shadow average, extrapolated to 30 days with a steady ten-day S3 retention and
10% contingency, is approximately **US$0.43/month**. This is a model forecast,
not a Cost Explorer forecast; no US$0.60 projected stop threshold has been met.
The newly reconciled eight UTC dates total **US$0.078667 shadow cost** under the
same assumptions. Daily compressed bytes and object counts were obtained from the
Project B S3 API on 2026-11-29; end-of-day retained bytes were used for the storage
line. This remains a model, not an invoice or a revised future 45-day-retention quote.
Cost Explorer's tagged actuals remain delayed and estimated. Project B's
raw-object count is the successful AT response count; rejected or timed-out AT
requests without an object are not counted as calls by this method.

S3 availability checkpoints under the revised rule:

- UTC 2026-11-20: 830 objects / 1,440 = **57.640%**; 610 object-minutes
  absent. This UTC date includes the pre-start boundary before the approved 10:12 UTC
  measurement start, so the raw ratio is retained as directed but is not evidence of
  610 post-start collector failures.
- UTC 2026-11-21: 656 objects and 191,637,840 bytes at this partial-day checkpoint;
  the provisional 656 / 1,440 ratio is **45.556%**. It is not a completed-day result
  and will be replaced by the final count after the UTC date closes.

### Interim check — 2026-11-21 21:26 NZDT

The local AWS CLI short-term login has expired, so historical Cost Explorer and S3
checks could not be completed in this run. No AWS resource was
changed. The Databricks API remained available: the hourly job is configured as
unpaused with five tasks, yet its run history contains only two manual runs from
2026-11-16 and no scheduled run during this measurement week. The landing Volume
contains 21 hourly archives totaling 316,248,724 bytes (about 302 MiB), still below
the 1 GB limit. This is an ingestion failure risk: bronze retention and landing cleanup
have not been verified, and no quota rejection has been observed because no scheduled
run was recorded. Check the job scheduler and run a supervised cloud acceptance before
the landing Volume reaches 1 GB. The Day 1 row remains partial until the window ends
at 23:12 NZDT and the AWS session is renewed.

### First cloud acceptance attempt — 2026-11-21

The owner renewed the short-lived AWS CLI login and the restricted Project-B role was
used for all AWS checks. A manual run of the deployed five-task Databricks job was
rejected before task startup with the workspace response that new runs for the
organization are temporarily disabled. SQL Warehouse statements were rejected at the
same time. This is the measurement week's **first Free Edition compute-quota
rejection**. The deployed job remains unpaused, has all five expected tasks, and has no
measurement-week run record; therefore bronze, silver, Lakeflow expectations, gold,
and publish could not be accepted. The public site returns HTTP 200 and contains the
direction/platform rendering and terminal-arrival explanation, but metrics remain an
empty array. No real-data cloud screenshot was produced because that would imply a
successful result that does not exist.

Collection and raw delivery remain healthy at the evidence points available to the
restricted role. The Project-B S3 bucket contained 1,362 successful raw objects
totaling 342,723,940 bytes at the check. Tagged Cost Explorer reported US$0.004598133
for 2026-11-20, marked estimated because billing data is delayed. The corresponding
partial shadow cost is approximately US$0.008 and the seven-day request/storage model
remains well below the US$0.60 operational stop threshold. CloudWatch metric access is
intentionally not being added. Daily collector availability instead comes from the
per-UTC-day S3 raw count divided by 1,440; p95 remains the M0 observed 4.442 s and is
explicitly not a cloud measurement.

The landing Volume contained 21 hourly archives totaling 316,248,724 bytes (about
302 MiB). At the observed rate it could reach 1 GB before the measurement week ends if
Free Edition compute remains disabled. A restricted-role Terraform plan of **0 add / 2
change / 0 destroy** was applied to protect the evidence:

- publisher Lambda now measures the landing Volume before upload and defers further
  uploads at 750 MiB without advancing its SSM cursor;
- raw S3 lifecycle retention was extended from 3 to 10 days, preserving the complete
  measurement week and a recovery window for later backfill.

Apply completed with the same totals. Live state confirms the 750 MiB limit, 10-day
retention, both schedules still enabled, and their unchanged 2026-11-27 10:12 UTC end
date. Once Databricks permits compute again, rerun this acceptance and backfill from
the retained S3 hours before publishing a real-data screenshot.

At this earlier checkpoint, the plan was to record tagged Cost Explorer/Budget
data and a request/storage/Lambda shadow calculation every day, keep UC Volume
raw below 1 GB after bronze ingestion, and report the first Databricks quota
rejection immediately. The later PM monitoring rule at the end of this file
supersedes the daily AWS login and single-rejection response. The then-planned
first cloud silver/gold acceptance was completed later; the final seven-day
report remains due after collection ends.

## SQL-free repair and compute recovery checks — 2026-11-21

Live API evidence confirmed that the deployed job name has a development prefix, but
its actual `pause_status` is `UNPAUSED`. It had no measurement-week scheduled runs, and
a manual run was rejected before task startup because organization compute was
temporarily disabled. Therefore the proposed automatic dev pause was not confirmed as
the live root cause; the dev duplicate still has to be replaced by prod after compute
recovers.

Query history contained five publisher queries against the gold table this week, with
5.403 seconds of query execution time in total. The Free Edition warehouse-events API
returned no usable endpoint, so warehouse start count and total running/idle duration
are **unverified**. Query duration is not being misreported as warehouse running time.

The publisher now reads the deterministic, evidence-masked `exports/metrics.json`
through the Files API. The five-stage job writes that file atomically after validating
gold; no SQL Statement API, warehouse ID, or gold SQL statement remains in the Lambda
configuration. The restricted-role Terraform plan was **0 add / 1 change / 0 destroy**
and changed only the publisher Lambda. Apply completed with those same totals, and a
post-apply check confirmed both SQL-related environment variables are absent. This
repair adds no AWS service and has no material monthly cost increase.

Databricks recovery is checked at most once per local date with one lightweight probe;
there are no same-day retries. Once it succeeds, deploy target `prod`, backfill retained
hours, validate all five stages, and only then remove the duplicate `dev` target. If it
is still unavailable on 2026-11-24, stop and report the approved supervised local
fallback using retained S3 raw data, with a two-hour maximum runtime.

The 2026-11-21 recovery check is the already-recorded manual run attempt: it was
rejected before task startup by the temporary organization compute restriction. It is
the sole compute probe for this local date and was not retried after this policy was
adopted.

### Daily catch-up — 2026-11-22 23:19 NZDT

Today's sole serverless compute probe was rejected before starting (HTTP 404,
organization compute temporarily disabled). No second compute attempt was made. The
Project-B dev job still has **zero measurement-week runs**; prod is not deployed.

The landing Volume contains **47 raw hourly archives, 688,226,948 bytes (656.34 MiB)**.
This is below the 750 MiB upload guard by 98,205,052 bytes, about seven more hours at
the observed average archive size. If compute remains disabled, the publisher will
defer uploads and preserve its cursor; the raw S3 objects remain the backfill source
under the 10-day lifecycle rule. The Volume is below the 1 GiB requirement.

The AWS CLI browser session expired. The restricted-role assumption did not succeed,
so the UTC 2026-11-21 final S3 object count, 2026-11-22 partial count, Project-tagged
Cost Explorer figures, Budget status, and daily shadow reconciliation are **pending**.
The prior S3 checkpoint remains a partial count and must not be used as the complete
UTC day. On the next authenticated local run, backfill both dates from historical
S3 and billing data. The M0 p95 is **4.442 s, not remeasured in the cloud**.

### Supervised recovery paused — 2026-11-23

Prod deployment and dev cleanup completed. The first prod backfill spent about 72
minutes in `volume_to_bronze` without completing an hourly archive; the later four
tasks never started. It was canceled to conserve Free Edition compute. The bronze
adapter was then changed to commit and remove one hourly archive at a time, bounding
driver memory and preserving completed hours across an interruption. A supervised run
of that version started at 00:57 NZDT and was canceled when the owner asked to pause.
The prod job schedule is now **PAUSED** with its approved six-hour cron unchanged, so
no automatic Databricks compute will run overnight. Resume under supervision from the
remaining landing archives; AWS collection and hourly delivery continue independently.

### Compute recovery and bounded backfill — 2026-11-23

Databricks compute had recovered no later than the owner's successful `SELECT 1` at
2026-11-22 23:39 NZDT. The production bundle was deployed without a development name
prefix, with serverless environment client `2` and the approved UTC schedule at 00:20,
06:20, 12:20, and 18:20. The duplicate development job and ETL pipeline were removed.
The production schedule is temporarily **PAUSED** during supervised recovery so that a
scheduled run cannot overlap the one-time backfill.

The workspace has one serverless SQL warehouse. Its 10-minute auto-stop is the minimum
accepted by this Free Edition workspace; an attempt to reduce it was rejected. Project
B's collector, publisher, and five-stage Databricks job no longer use the SQL Statement
API or the warehouse. After the one permitted billing diagnostic, the warehouse was
explicitly stopped.

The one-time `system.billing.usage` diagnostic exposed rows only for 2026-11-16. That
date recorded 2.198698 units for serverless SQL and 0.213655 units for serverless Jobs,
so SQL usage was about 10.3 times Jobs usage. Storage was 0.140131 units and networking
was negligible. This is strong evidence that the old hourly publisher's SQL wakeups
were the primary quota consumer, but the available system table does not attribute
each warehouse start to an individual publisher request, so per-call causation remains
unverified.

The initial bronze backfill accumulated all hourly archives in one Python list and was
canceled after about 72 minutes without a completed archive. The adapter was changed
to commit and remove one archive at a time. Because one canceled attempt had already
committed and deleted a file before its Auto Loader checkpoint advanced, recovery uses
a new checkpoint. Free Edition serverless rejected the attempted
`spark.sql.files.ignoreMissingFiles` setting, so it was removed. A later attempt
processed 18 files before a long microbatch exhausted the Java heap. The final bounded
configuration uses `cloudFiles.maxFilesPerTrigger=1` and a fresh checkpoint. It
successfully completed the retained backlog: landing fell from 48 files / 733,429,064
bytes to 2 files / 61,164,849 bytes, with the final two files having arrived after the
run began rather than being skipped.

The original silver adapter attempted one full-history ordered iterator and failed
twice with Spark Connect internal errors. The recovery adapter reads distinct UTC
hours in order, processes one hour at a time, and keeps one shared
`ObservedArrivalTracker` across hour boundaries. The tracker's historical update index
is partitioned by trip rather than rescanned globally for every trip, and it returns
only arrivals added by the current snapshot. The shared core semantics and normalized
replay hash are unchanged. The optimized silver task completed in about 23 minutes,
after an earlier 69-minute quadratic implementation was canceled without completing.

The supervised five-stage production run completed bronze, silver, Lakeflow
expectations, and gold. Publish initially failed because Spark Connect does not
implement DataFrame `toJSON()` in this workspace; changing the export to collected
row dictionaries and repairing only the failed task succeeded. No SQL warehouse was
used. A serverless acceptance summary recorded:

- bronze: 26,826,273 rows;
- silver: 746,288 rows, including 276,750 strict time-elapsed observations (37.08%);
- gold: 39,199 route/direction/stop/period groups;
- 32,309 groups below the public evidence threshold, whose delay and headway fields
  are masked by the export;
- coverage range 0–100%, mean 32.33%;
- accepted median delays from -1,150 to 2,516 seconds, mean 17.46 seconds;
- accepted median headways from 12 to 14,399 seconds, mean 3,223.84 seconds;
- landing: zero files and zero bytes after bronze cleanup.

The initial acceptance exposed implausible delay and headway extremes. The shared
core now retains delay events outside -30 to +120 minutes as low-confidence evidence
but excludes them from primary metrics. Headways are calculated only between arrivals
on the same GTFS service date and only for gaps of at most four hours, so overnight or
long no-service gaps are not reported as bus headways. Tests cover both rules, and the
local/AWS-contract replay hashes remain identical.

The production schedule was restored to **UNPAUSED** after acceptance. Its cron remains
UTC 00:20, 06:20, 12:20, and 18:20, and its serverless environment remains client `2`.
The measurement-week raw S3 lifecycle remains 10 days because retained Volume data was
successfully processed; no 14-day retention change is required.

### First periodic run and 15-minute gate — 2026-11-23

The first production periodic run started at 19:20 NZDT and succeeded, but took
**33.1 minutes**. Stage durations from the Jobs API were bronze 1.2, silver 21.7,
Lakeflow validation 0.7, gold 9.1, and publish 0.4 minutes. Since the total exceeds
the PM's 15-minute threshold, the production Databricks schedule was immediately
changed to **PAUSED** and verified through the Jobs API. Its six-hour cron is unchanged.
The existing silver adapter scans every bronze hour and rebuilds stage, while gold
scans historical bronze and silver, so neither is incremental; this is the concrete
cause of the high per-run cost. The next periodic run must not be enabled until the
incremental design is implemented and validated. AWS collection and hourly raw upload
continue under their existing end dates.

One serverless diagnostic scanned bronze by source archive, archive member, feed
timestamp, trip/service date, and stop sequence: **57 source hourly archives**, with
**zero duplicate event keys, zero excess rows, and zero affected archives** among
26,826,273 bronze rows. The existing silver stage has 746,288 distinct observed
events; there is no evidence that an hourly package was written twice.

The same diagnostic reconstructed the former gold rules from the materialized silver
events without starting a SQL warehouse. Before/after comparison:

| Metric | Before correction | Corrected gold |
|---|---:|---:|
| Route/stop/period groups | 39,199 | 39,199 |
| Evidence-insufficient groups | 32,297 | 32,309 |
| Group median delay, p50 across groups | 21.5 s | 22 s |
| Group median delay range | -6,861 to 2,516 s | -1,150 to 2,516 s |
| Group median headway, p50 across groups | 3,687 s | 2,664 s |
| Group median headway range | 12 to 178,389 s | 12 to 14,399 s |

The before-correction medians were reconstructed from the retained silver rows; the
after-correction p50 uses Spark `percentile_approx` across published gold groups.
The ranges came from the two serverless acceptance summaries. Both columns describe
the same materialized data window, not independent service days.

### Incremental repair under supervision — 2026-11-23

The new silver adapter stores a compressed active-trip tracker and its last processed
feed timestamp in the Project-B UC Volume. On each invocation it filters bronze to
timestamps after that waterline; each completed hour is merged by
`trip_id`/`trip_start_date`/`stop_sequence`, and the tracker state advances only after
the table merge. Active predictions and confirmed keys survive across six-hour runs.
The one-time migration uses a six-hour overlap and merges by the same identity keys.
Bronze now checks the source archive path before append, so a replay after table
commit but before Auto Loader checkpoint commit does not double-write an hour.

The new gold adapter stores aggregate group state and the last bronze feed timestamp
in the Project-B Volume. It initializes once from existing gold and high-confidence
silver without reprocessing historical raw archives; later runs update only groups
touched by new scheduled/bronze eligible events or newly confirmed silver events.
The full 39,199-group initial state was created successfully. The retained gold table
continues to contain the accepted repaired metrics.

One supervised five-stage run of the deployed incremental code completed in **5.6
minutes**: bronze 0.96, silver 2.65, Lakeflow validation 0.88, gold 0.65, and publish
0.43 minutes. Silver processed seven feed hours including the migration overlap and
reported 55,762 observed candidates. Gold found no bronze feed timestamp beyond its
initial state waterline, so updated zero groups; a later run with genuinely new bronze
hours is still required to prove the gold delta path. The production schedule remains
**PAUSED** pending that evidence. No compute quota rejection occurred during this run.

The public CloudFront `data/metrics.json` still contained only the pre-recovery empty
array at this check, so the two required real-data screenshots are pending. The AWS
CLI login has not completed its one-time authorization-code exchange; Project-tagged
billing, daily S3 counts, shadow cost, and publisher guardrail history remain pending
and must not be represented as zero or healthy.

### AWS catch-up and first real publication — 2026-11-23

The owner completed a fresh AWS CLI short-term login; all AWS reads and the one
Project-B publisher invocation used the restricted deployer role. The final
UTC-day S3 and Project-tagged Cost Explorer figures appear in the daily table above.
The restricted role's `ce:GetCostForecast` request was denied; no official
Project-tagged forecast is available. The monthly US$0.43 figure is explicitly
the shadow-model projection. The publisher cursor
lagged the available raw S3 hours, but the restricted identity has no publisher
CloudWatch log read permission. Whether the 750 MiB guard specifically deferred
any past upload remains **unverified**; a lagging cursor alone does not prove it.

The first supervised publisher invocation failed with `Runtime.OutOfMemory` at
128 MiB. The restricted-role Terraform plan was **0 add / 1 change / 0 destroy**,
changing only Project B's publisher Lambda from 128 to 512 MiB; apply matched the
plan. The next single invocation succeeded in about 16 seconds, uploaded one
61-snapshot hourly archive, and published the gold export. The public CloudFront
JSON now contains **39,199 groups**, including **32,309** evidence-insufficient
groups. Those groups have delay and headway fields masked. The website visibly
shows route short names, stop names, direction and platform when present, coverage,
sample counts, and the terminal early-arrival explanation. Evidence:
`docs/evidence/m2-cloud-silver-gold.png` and
`docs/evidence/m2-cloud-insufficient-masked.png`. Neither screenshot shows AWS
identifiers, bucket names, credentials, or the Databricks workspace address.

After another completed hour was delivered, one supervised five-stage prod run
was started to exercise a genuinely non-empty gold increment. The scheduled
prod run remains **PAUSED** until its result and duration satisfy the 15-minute
gate. The collector and hourly AWS publisher remain under the approved cloud
measurement end date.

That run finished successfully in **10.79 minutes**, below the PM's 15-minute
gate, with no Free Edition quota rejection. Stage durations were bronze 5.44,
silver 2.54, Lakeflow validation 0.69, gold 1.63, and publish 0.45 minutes.
Silver read **three new feed hours** and emitted 56,996 observed candidates;
gold used its persisted feed waterline, counted 64,111 newly eligible events,
and updated 21,814 affected groups. This is the first verified non-empty gold
increment, compared with the prior zero-delta 5.6-minute supervised run and
the old full-history 33.1-minute periodic run. The different input-hour counts
and serverless startup times mean the durations are directional evidence, not
a controlled benchmark. The gold checkpoint advances only after its Delta
MERGE; a retry from the old checkpoint recomputes the same group rows.

One subsequent publisher invocation succeeded and published the new export.
CloudFront now serves **42,217 groups**, of which **35,122** are evidence
insufficient and have no delay/headway numbers. Among the 7,095 public groups
with sufficient evidence, group median delay spans **-829 to +644 seconds**
with median **4 seconds**; group median headway spans **11 to 13,391 seconds**
with median **1,807.5 seconds**. The earlier corrected snapshot had 39,199
groups, 32,309 masked, group-delay median 22 seconds (range -1,150 to +2,516),
and group-headway median 2,664 seconds (range 12 to 14,399). The newer window
includes additional eligible groups; the before/after medians are therefore
not a same-population experiment. The two screenshots were refreshed from this
42,217-group public version. The landing Volume held two archives totaling
52,861,849 bytes after the final publisher push, below the 1 GiB cap.

The prod six-hour schedule was restored to **UNPAUSED** through the Jobs API
and verified with UTC cron `0 20 0,6,12,18 * * ?`; `resources/jobs.yml` matches
the live state. The next actual scheduled run at 12:20 UTC remains to be
observed; if it exceeds 15 minutes or is quota-rejected, pause immediately.

The publisher SSM cursor was then found twelve completed source hours behind
the available S3 raw data. Under the 750 MiB Volume guard, the restricted role
manually invoked the existing publisher twelve times; all twelve uploads
succeeded, each with 60 snapshots, and the cursor caught up through the last
completed 09:00 UTC hour. No new AWS resource was created. The landing Volume
held 14 hourly archives / **331,089,436 bytes** after this catch-up, below
750 MiB and 1 GiB. The next six-hour job will consume these accumulated
archives using `availableNow`; its duration may differ from the three-hour
incremental acceptance and is subject to the same 15-minute pause gate.

The supervised catch-up immediately confirmed that distinction: after **15.7
minutes**, bronze was still processing the accumulated archives and no later
task had started. Cancellation completed at **16.66 minutes** with bronze
marked CANCELED and all downstream tasks UPSTREAM_CANCELED. The prod
schedule was already **PAUSED**. The `resources/jobs.yml` desired state was
returned to PAUSED as well. Bronze had removed nine of the fourteen landing
archives before cancellation; the remaining five totaled **93,702,698 bytes**
at the checkpoint. Because bronze commits and cleans one archive at a time,
completed archives remain durable, while silver/gold/publication did not run
for this catch-up. Do not infer a successful full catch-up from the smaller
Volume. The next processing attempt requires a bounded backlog strategy and
another supervised ≤15-minute acceptance; there will be no automatic retry.

### Six-archive cap and revised runtime gate — 2026-11-24 NZDT

The PM accepted M2 cloud data and, at this checkpoint, revised the per-run
rule: **up to 20 minutes normal; over 25 minutes or any compute quota rejection
paused the schedule and required a report**. This was later superseded by the
final measurement-week monitoring rule below. The bronze adapter now exposes
`--max-archives-per-run` (default and deployed value **6**). It atomically moves
up to six oldest `.zip` hourly archives to a dedicated queue before starting
Auto Loader `availableNow`. Later arrivals remain in landing for the next run.
It removes queued archives only after the stream and its checkpoint finish;
retries use the retained queue and the bronze source-path duplicate guard.
The `bronze-v4` checkpoint belongs solely to this bounded queue. The job
schedule remained PAUSED throughout deployment and the first supervised run.

The first bounded run started with **5 landing files**, of which **4 were
`.zip` hourly archives** and one was a leftover `.tmp`; it staged exactly four
archives. The five tasks all succeeded in **23.05 minutes**: bronze 4.05,
silver 13.27, quality 0.72, gold 4.57, publish 0.41 minutes. Silver processed
13 previously unprocessed feed hours because the prior overlong run had
completed bronze but canceled downstream tasks. Gold updated 34,603 groups.
Afterward landing held **one `.tmp` file / 28,498,744 bytes and zero `.zip`
archives**. The `.tmp` was a valid temporary copy of the 2026-11-22 18:00 UTC
hour, older than the verified 2026-11-23 09:59 UTC silver waterline. It was
removed through Files API after the manifest and waterline check; S3 retains
the source hour. A later Files API listing showed one newly uploaded `.zip`
archive and no `.tmp`. This catch-up succeeded below the
25-minute mandatory stop threshold but above the 20-minute normal band; it
is not yet evidence that a steady six-hour increment meets the normal band.

Production five-stage Jobs API history grouped by **NZ start date** shows
71.72 total run-minutes on 2026-11-22 (one canceled backfill) and **327.53
total run-minutes on 2026-11-23** (13 runs, including manual repair,
successful runs, failures and cancellations). This is elapsed job time, not
DBUs. The most recent `system.billing.usage` diagnostic exposed only
2026-11-16 rows; Jobs DBUs for these two dates are **not yet available**.
No SQL warehouse was started for this daily runtime accounting.

Local phase timing on five real compressed AT snapshots found median per
snapshot: gzip 3.70 ms, protobuf decode 33.63 ms, and Python row
materialization 22.25 ms for about 13,726 stop updates. Extrapolating to a
60-snapshot hour gives **3.57 seconds** of local Python processing. The first
bounded cloud run averaged **60.8 seconds per archive**, including serverless
startup, Auto Loader microbatches, full-table duplicate lookups, and Delta
appends. These measurements show Python parsing is a minority of the elapsed
time; they do not yet distinguish the three Spark-side components. Per-archive
timing records are now written to the Project-B Volume state directory during
the next run, without source paths or credentials in logs. The optimization
candidate is to replace each archive's full bronze-table duplicate scan with
Delta idempotent transaction IDs, then benchmark two-archive write batches
while keeping memory bounded. Neither change will be deployed until the
timing split is inspected and replay/duplicate tests pass. The shared core
decode semantics remain unchanged.

The next supervised run must validate an ordinary six-hour processing window
at **≤20 minutes** and a landing queue of at most six archives. Only then may
prod be restored to UNPAUSED. Every run records landing `.zip` count before
and after, job total minutes, per-task minutes, and any quota rejection.
After the 2026-11-27 23:12 NZDT cloud stop, the next attended Codex session
must process remaining hourly archives and publish once, then generate the
seven-day report. Databricks schedule will be returned to PAUSED after the
measurement week pending the PM's operating decision.

### Daily monitor — 2026-11-24 10:20 NZDT

The prod Databricks schedule remains **PAUSED**; the Jobs API shows one prod
job and no additional completed run since the 23.05-minute bounded run.
The Volume landing directory contains **10 `.zip` hourly archives / 120,144,824
bytes**. This is below 1 GiB and the 750 MiB publisher upload guard, but four
archives exceed a single six-archive run and the backlog is growing while
processing is paused. Today's completed prod job runtime is **0 minutes at
this checkpoint**; the 2026-11-23 NZ total remains 327.53 minutes, including
repair attempts and cancellations. Jobs DBUs for these dates remain
unavailable from the last permitted billing-table diagnostic.

The AWS short-lived CLI session has expired. Per the monitoring policy no
new login was attempted: the final 2026-11-23 UTC and partial 2026-11-24 UTC
S3 counts, Project-tagged actual cost, forecast, and shadow reconciliation are
**pending**, not zero. The cloud collector/publisher schedules were not changed.
The next supervised run should first record the then-current landing count,
process at most six archives, record the remaining count and total duration,
and keep prod PAUSED until a normal six-hour increment is accepted.

### PM operating rule revision — 2026-11-24 NZDT

PM approved unattended prod scheduling with a **1,800-second cloud job timeout**,
`max_concurrent_runs=1`, and bronze's six-archive limit. The production bundle
was deployed and the Jobs API verified one prod job, `UNPAUSED`, UTC cron
`0 20 0,6,12,18 * * ?`, serverless client `2`, timeout 1,800 seconds, one
concurrent run, and bronze parameters `--max-archives-per-run 6`. The source
`resources/jobs.yml` matches these settings. A single timeout or Free Edition
quota rejection leaves the schedule running; **two consecutive** such results
are the pause-and-report trigger. The local daily monitor checks run history
when Codex is available; the cloud job timeout itself does not need the
owner's computer. Source archives remain in Project B S3 for the configured
retention period, while the Volume upload guard stops at 750 MiB.

The PM also deferred AWS daily login. During the remaining measurement week,
the daily monitor records Databricks run results, total job minutes, and
landing backlog. Project-tagged cost and S3 object counts will be backfilled
from historical AWS data after the 2026-11-27 23:12 NZDT collection stop and
the owner's next login. Those values remain **pending**, never assumed zero.
After final backlog processing, publication, and report generation, the
Databricks schedule remains UNPAUSED pending PM's operating decision; no new
raw uploads should arrive after the AWS Scheduler end date.

The first six-archive profiling run began with twelve landing `.zip` files.
It processed six archives in the bronze task in **2.40 minutes**. Per-archive
instrumentation summed **8.565 s** for source-path duplicate checks,
**7.829 s** for gzip/protobuf parsing and Python row construction, and
**36.182 s** for Delta append across the six archives (297,777 stop rows).
Median check, parse, and append times were 0.877, 0.260, and 2.090 s,
respectively. The remaining time is Auto Loader/serverless startup, file
discovery, and microbatch overhead. The current code's unpartitioned
`adapter_source_path.endswith(...)` query can inspect the historical path
column across the 26M-plus-row bronze table; even though it was not the
dominant measured cost here, it scales with table history. A small Delta
`ingested_archives` registry was deployed: it records PENDING before bronze
append and COMMITTED afterward, with a full bronze fallback scan only for
pending retries or archive hours already within the one-time historical
watermark. This preserves idempotence if a run stops between commits. The
first scheduled run after deployment remains to be measured; deployment alone
does not establish the 30-second-per-archive target. The registry also logs
the bronze Delta file count and size so a small-file decision can use actual
evidence.

The first profiling run was manual and finished all five tasks in **8.53
minutes** (bronze 2.40, silver 3.72, quality 0.69, gold 1.26, publish 0.42).
At the later read-only check, landing held **6 hourly archives / 146,973,138
bytes**. The online job still reported the approved cron, UNPAUSED state,
1,800-second timeout, single concurrency, bronze limit six, and client `2`.
No registry-based scheduled result was available at that check.

At a steady six-hour collection rate, six new hourly archives arrive between
six-hour jobs, exactly matching the six-archive cap. An existing backlog may
therefore stay level until collection ends; after the cloud stop, scheduled
runs can drain it. The cap and schedule remain as approved, and the final
measurement-week catch-up will verify that all retained hours were processed.

### PM archive cap revision — 2026-11-24 NZDT

PM approved increasing the per-run bronze cap from six to **twelve** hourly
archives because the measured per-archive check, parse, and Delta append time
was about nine seconds while serverless and Auto Loader fixed overheads
dominated. The job keeps its 1,800-second timeout, one concurrent run,
UNPAUSED schedule, UTC cron, and client `2`. Bronze now records the landing
`.zip` count before staging and after committed archives are cleaned; the
Jobs API provides the complete run and per-task elapsed times. The daily
monitor will record those figures and the processed archive count for each
scheduled run. Two or three runs are expected to reduce backlog below six,
subject to concurrent hourly uploads. The trial rule was to restore the cap
to six if a run exceeded **25 minutes**; that rollback happened and is recorded
below. Two consecutive timeouts or compute quota rejections trigger schedule
pause and reporting. The twelve-archive configuration is historical, not the
current production limit.

The prod bundle validation and deployment succeeded. A read-only Jobs API
check confirmed the online bronze argument is `--max-archives-per-run 12`;
the schedule remains UNPAUSED at UTC `0 20 0,6,12,18 * * ?`, with timeout
1,800 seconds, one concurrent run, and client `2`. The landing directory held
seven hourly archives / 170,758,687 bytes before the next scheduled run.
The first twelve-cap scheduled result is pending and must be measured from
the run history, not inferred from deployment success.

#### First scheduled twelve-cap run and threshold rollback

The UTC 2026-11-24 00:20 scheduled run started with **7** landing archives
(170,758,687 bytes), processed and cleaned all **7**, and left **0** at its
completion check. All five tasks succeeded, but the job took **28.29
minutes**, exceeding PM's 25-minute cap. Task durations were bronze **14.54**,
silver **9.85**, Lakeflow quality **0.70**, gold **2.77**, and publish **0.41**
minutes. The sum differs slightly from the job duration because of task
transitions and rounding. There was no quota rejection or timeout in this
run; the consecutive timeout/quota-rejection count remains zero. On the NZ
2026-11-24 day, the two completed prod jobs totaled **36.82 elapsed minutes**
(8.53 manual plus 28.29 scheduled). Jobs DBUs remain unavailable from the
last permitted billing-table check; no SQL warehouse was started to obtain
them.

The seven scheduled archives contained **6,544,145** bronze rows, versus
297,777 rows in the earlier six-archive profile. Their per-archive measured
phases had a **102.273-second median** and **134.526-second maximum**. Across
all seven, registry lookup took 1.635 s, pending registration 20.258 s,
parsing/row construction 148.021 s, Delta append 539.774 s, and committed
registration 33.107 s; no full-bronze fallback scan was needed. The earlier
rough nine seconds per archive came from far smaller archives and does not
predict this data window. The bronze task also included one-time registry
bootstrap, Auto Loader startup, and checkpoint work. `DESCRIBE DETAIL` showed
bronze Delta files decreasing from 32 to 22 while this task ran, so there is
no evidence for a separate `OPTIMIZE` now. The 30-second-per-archive target
was **not met**. Speed work is deferred until after the measurement week.

The approved rollback was performed immediately after the elapsed job time
crossed 25 minutes. The prod bundle again sets `--max-archives-per-run 6` in
both Python default and `resources/jobs.yml`; the Jobs API verified six,
UNPAUSED, the same UTC cron, 1,800-second timeout, single concurrency, and
client `2`. The in-flight twelve-cap run was allowed to finish under its
cloud timeout. Future six-hour runs remain scheduled; the next scheduled
result will determine whether the smaller cap stays within the runtime
threshold. The requested two-to-three-run backlog projection under cap 12
is superseded by this measured rollback.

### Final PM monitoring rule for the rest of the measurement week

Keep the deployed configuration unchanged: bronze cap **6**, cloud job timeout
**1,800 seconds**, `max_concurrent_runs=1`, `UNPAUSED`, and UTC cron
`0 20 0,6,12,18 * * ?`. A run exceeding **25 minutes** is recorded with its
total and five task durations, processed archive count, and landing backlog
before and after; it triggers **no configuration change or other action**.
The earlier nine-second-per-archive estimate from the small sample is void.

For a **single timeout**, check which source-hour archives have committed in
the `ingested_archives` registry and bronze, which archives remain in the
landing/processing queue, and whether the next run resumes from the retained
archives. Compare bronze source-hour and member identities against the archive
manifest and registry to rule out a second append of the same rows after the
retry; record the evidence and outcome. A single compute quota rejection is also
recorded without pausing. **Two consecutive** timeouts or quota rejections
remain the only such trigger to pause the prod schedule and report to PM.
Do not start a SQL warehouse just to inspect Jobs DBUs; record them as
unavailable when the existing non-warehouse path has no data.

Post-measurement-week speed backlog, with no code changes now: combine bounded
Delta appends and reduce Auto Loader microbatch overhead. Each candidate must
preserve source-hour idempotence and the normalized replay hash, and must be
benchmarked on representative high-volume archives before deployment.

### Daily Databricks monitor — 2026-11-24 22:08 NZDT

The UTC 06:20 scheduled run succeeded in **27.19 minutes**. Stage durations:
bronze **13.27**, silver **9.96**, quality **0.69**, gold **2.81**, publish
**0.41** minutes. Bronze started with **6** hourly archives, processed and
cleaned **6**, and left **0** immediately afterward. A later Files API check
found **3** newly arrived archives / **68,912,992 bytes**. The earlier UTC
00:20 run succeeded in 28.29 minutes and processed 7 of 7 archives, as
recorded above. Thus both scheduled runs exceeded 25 minutes and were
**recorded without any action**, under the final PM rule. Neither timed out
nor was rejected for quota; the consecutive timeout/quota-rejection count is
zero. The two scheduled jobs consumed **55.48 elapsed minutes**. Including
the earlier 8.53-minute manual profiling run, NZ 2026-11-24 completed prod
job time is **64.01 minutes** across three runs. These are elapsed minutes,
not DBUs; Jobs DBUs remain unavailable without starting the SQL warehouse,
which was not done. The prod job still reports UNPAUSED, the approved UTC
cron, 1,800-second timeout, single concurrency, client `2`, and the six-archive
bronze limit.

### Daily Databricks monitor — 2026-11-25 11:35 NZDT

Two further scheduled runs completed successfully, with no timeout or compute
quota rejection:

| UTC start | Total | Bronze | Silver | Quality | Gold | Publish | Archives before / processed / after |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2026-11-24 12:20 | 20.39 min | 7.74 | 9.33 | 0.70 | 2.21 | 0.38 | 6 / 6 / 0 |
| 2026-11-24 18:20 | 11.06 min | 4.04 | 4.54 | 0.69 | 1.33 | 0.41 | 6 / 6 / 0 |

Task durations are minutes and may differ slightly from the total because of
transitions and rounding. These two runs account for **31.45 elapsed job
minutes** on NZ 2026-11-25 so far. A subsequent Files API check showed
**4** newly arrived landing archives / **110,493,190 bytes**, well below the
1 GiB Volume limit. The job remains UNPAUSED with the approved six-archive
cap, 1,800-second timeout, single concurrency, UTC cron, and client `2`.
The consecutive timeout/quota-rejection count is **zero**. No SQL warehouse
was started for this check; Jobs DBUs remain unavailable through the
existing non-warehouse evidence path.

### Daily Databricks monitor — 2026-11-25 22:39 NZDT

The next two scheduled runs also completed successfully:

| UTC start | Total | Bronze | Silver | Quality | Gold | Publish | Archives before / processed / after |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2026-11-25 00:20 | 26.09 min | 13.32 | 8.86 | 0.69 | 2.76 | 0.42 | 6 / 6 / 0 |
| 2026-11-25 06:20 | 23.96 min | 10.99 | 9.12 | 0.70 | 2.71 | 0.42 | 6 / 6 / 0 |

The 26.09-minute run exceeded 25 minutes and was recorded without action,
as PM directed. No run timed out or received a compute quota rejection;
the consecutive count remains **zero**. A later Files API read found **3**
new landing archives / **45,589,438 bytes**, below the Volume limit. The
four completed runs on NZ 2026-11-25 total **81.50 elapsed minutes**. Stage
durations are minutes and may differ slightly from totals due to transitions
and rounding. Jobs DBUs remain unavailable through the permitted path; no
SQL warehouse was started. The prod schedule and six-archive cap remain
unchanged.

### Daily Databricks monitor — 2026-11-26 21:58 NZDT

Four scheduled runs since the prior record all succeeded:

| UTC start | Total | Bronze | Silver | Quality | Gold | Publish | Archives before / processed / after |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2026-11-25 12:20 | 18.37 min | 6.45 | 8.63 | 0.70 | 2.14 | 0.42 | 6 / 6 / 0 |
| 2026-11-25 18:20 | 10.76 min | 3.87 | 4.37 | 0.69 | 1.35 | 0.45 | 6 / 6 / 0 |
| 2026-11-26 00:20 | 26.44 min | 13.46 | 9.02 | 0.69 | 2.84 | 0.40 | 6 / 6 / 0 |
| 2026-11-26 06:20 | 26.96 min | 12.90 | 9.78 | 0.69 | 3.13 | 0.43 | 6 / 6 / 0 |

The last two runs exceeded 25 minutes and were recorded without action under
the final PM rule. None timed out or received a quota rejection, so the
consecutive count remains **zero**. Each run processed six archives and left
zero immediately afterward; a later read found **3** new landing archives /
**68,364,884 bytes**. The four completed runs on NZ 2026-11-26 totaled
**82.53 elapsed minutes**. Stage durations are minutes and may differ from
job totals because of transitions and rounding. Jobs DBUs remain unavailable
through the permitted non-warehouse path; no SQL warehouse was started.
Online settings still show UNPAUSED, the approved UTC cron, six-archive cap,
1,800-second timeout, single concurrency, and client `2`.

### Daily Databricks monitor — 2026-11-27 22:13 NZDT

The UTC 2026-11-26 12:20 scheduled run succeeded in **21.48 minutes**.
Bronze took **7.89**, silver **9.98**, quality **0.69**, gold **2.45**, and
publish **0.43** minutes. It started with **6** hourly archives, processed
and cleaned **6**, and left **0** immediately afterward. No timeout or
compute quota rejection occurred; the consecutive count remains **zero**.
This is **21.48 elapsed job minutes** for NZ 2026-11-27 so far. Jobs DBUs
remain unavailable through the permitted non-warehouse path; no SQL
warehouse was started.

A later read-only Files API check found **21** new `.zip` archives totaling
**438,903,080 bytes** in the landing directory. This is below both the
750 MiB upload guard and 1 GiB Volume cap, but it is a material backlog:
at the unchanged six-archive limit it requires at least four successful
runs to clear if no more archives arrive. The cause of the jump from the
previous three-archive check is **unverified** from Databricks evidence
alone. The approved cloud collector stop is due at 2026-11-27 23:12 NZDT;
the Databricks schedule remains UNPAUSED afterward to drain retained files.
No configuration or code was changed. Cost and S3 source counts remain
pending the owner's post-week AWS login.

### Post-stop monitor — 2026-11-29 00:35 NZDT

The latest recorded prod scheduled run remains the successful UTC
2026-11-26 12:20 run described above. The seven subsequent six-hour cron
slots through UTC 2026-11-28 06:20 produced **no run records**, although
the Jobs API still reports `UNPAUSED`, the approved cron, 1,800-second
timeout, one concurrent run, client `2`, and six-archive limit. Two attempts
to start one final catch-up run through Jobs API both returned HTTP 404 with
`FEATURE_DISABLED`; **no run was started**. The API indicates that triggering
new runs is temporarily disabled at the workspace level. The exact cause and
recovery time are **unverified**. These rejected API requests are not counted
as completed job time or as two scheduled-run quota rejections, so the
consecutive timeout/quota-rejection pause condition has not been established.
No further manual start was attempted.

The Project B landing Volume contains **22** retained raw files totaling
**454,730,566 bytes**. The backlog is below the 750 MiB upload guard and
1 GiB Volume cap, but the final bronze, silver, gold, and publication catch-up
is blocked while new jobs cannot start. The last completed prod job minutes
remain **21.48** for NZ 2026-11-27. NZ 2026-11-28 and the partial
2026-11-29 have **zero observed prod runs** in the Jobs API, not an inference
that the platform consumed zero billable compute. No SQL warehouse was
started. AWS collection stop, final S3 counts, tagged cost, and any S3 hours
not yet uploaded require the owner's post-week AWS login and remain
**unverified**. The seven-day summary and final publication are pending
Databricks job recovery and source reconciliation. The prod schedule was
not changed. This was the state at the timestamp of that entry; the AWS
evidence below supersedes its pending AWS items.

### Post-stop AWS reconciliation — 2026-11-29 NZDT

The owner completed the normal AWS Console sign-in in Codex's in-app browser.
All subsequent reads used the existing Project-B restricted role. No AWS
configuration was changed and no CLI device-login flow was used.

Both Project-B Scheduler detail pages show `ENABLED` with the same end date,
**2026-11-27 10:12 UTC**. The state flag is a control-plane setting; the end
date is the approved cloud-side stop. Direct inspection of the Project-B raw
object date folders found dates 20–27 November only, no 28 November folder.
On 27 November, the last hour folder was 10 UTC with 12 objects; there were
no later hour folders. Together these observations support that collection
stopped at the planned boundary. They do not independently prove the exact
last invocation timestamp inside the 10 UTC hour.

The S3 console reports each hour folder's object count. Summing all 24 hour
folders for each complete UTC day gave the following **object-count proxy**.
It counts successful immutable writes, not every attempted AT request or
distinct minute; an hour with 61 objects can offset one with 59 in the
daily ratio. The Project B S3 API subsequently supplied daily compressed-byte
totals on 2026-11-29; the daily table above records them.

| UTC day | Raw objects | Object-count availability | Hour-level finding |
|---|---:|---:|---|
| 20 Nov | 830 | 57.639% of 1,440 | Planned start was 10:12 UTC; this is a boundary day, not a full-day failure rate. |
| 21 Nov | 1,440 | 100% | Previously confirmed by the historical API count. |
| 22 Nov | 1,440 | 100% | Previously confirmed by the historical API count. |
| 23 Nov | 1,440 | 100% | UTC 18 had 59 and UTC 20 had 61; the daily net is 1,440. |
| 24 Nov | 1,439 | 99.931% | UTC 23 had 59; the daily net is one short. |
| 25 Nov | 1,331 | 92.431% | UTC 03/04/05 had 54/7/11 objects, respectively. |
| 26 Nov | 1,440 | 100% | Hourly counts net to 1,440. |
| 27 Nov | 612 | 42.5% of 1,440 | Planned stop was 10:12 UTC; 612 objects were found before the boundary. |

The seven-day window has **9,972 raw objects** against **10,080 planned
60-second intervals**, a net shortfall of **108 objects** and **98.929%**
object-count availability. The two boundary days contribute 830 and 612
objects respectively; the six complete UTC days contribute 8,530 / 8,640,
or **98.727%**. Because the start day has two more objects than its 828
nominal post-start minute slots, and some hours have 59 or 61 objects,
the 108-object net shortfall must not be described as exactly 108 distinct
failed minutes without a timestamp-level uniqueness check. At 9,972
successful writes, observed AT usage is below the 35,000/week quota;
failed requests without an S3 object remain uncounted.

Cost Explorer was filtered to the case-sensitive
`Project=akl-bus-reliability` tag, UTC 20–28 November, and daily unblended
cost. The console shows **US$0.07 total tagged estimated cost**. Its daily
display rounds 20 and 28 November to US$0.00 and each 21–27 November day
to US$0.01; these rounded cells cannot replace the earlier precise
20–22 November API figures. The tagged total is below the US$0.60 operating
stop threshold. It is an estimated, delayed billing figure, not a final
invoice. Official tagged forecast remains **unavailable** to this role;
the existing approximately US$0.43/month shadow forecast is a model, not
an AWS forecast. The 23–27 November shadow-model entries were reconciled
from the S3 API's daily compressed bytes on 2026-11-29 and are shown above.
The restricted role can read the targeted Scheduler and
S3 resource pages but cannot list all schedules or all buckets, and the
Budget console denies this role's account billing view. No permissions were
expanded for the reconciliation.

The 2026-11-29 00:35 NZDT Databricks run-now requests already served as
today's recovery check and both returned `FEATURE_DISABLED`. In line with
the one-check-per-day rule, no third compute attempt was made. The retained
22-file landing backlog and the missing seven scheduled run records remain
unresolved. The final processing, publication, gold coverage and strict
observed-arrival statistics cannot be certified until a new job can run.

### Stage 1 processing pause — 2026-11-29 NZDT

PM changed the processing architecture to move observed-arrival tracking
into the hourly AWS publisher and reduce Databricks to daily event ingestion.
To protect the remaining Free Edition capacity, the existing prod job was
changed through the Jobs API from `UNPAUSED` to **`PAUSED`** and read back
successfully. Its existing six-hour cron, 1,800-second timeout, and single
concurrency were unchanged. `resources/jobs.yml` now also says `PAUSED`,
preventing a later bundle deploy from silently resuming the old flow.
No compute job was started or retried. The retained 22 landing files and
bronze/silver/gold tables were not changed or deleted. There will be no
further Databricks startup check before PM approves the redesigned path.

### Final local report outcome — 2026-12-03 NZDT

The PM approved final reporting from the verified 169 event files without
waiting for Free Edition compute. The local fixed-window gold was materialized
again: 47,728 groups and the same normalized SHA-256 as the two earlier local
runs. The export and manifest were uploaded through Files API, and one manual
publisher invocation released the result. The public HTML and metrics both
returned HTTP 200; 36,346 insufficient groups have their values masked. The
site names the local target and exact UTC window. The 2026-12-03 single tiny
Databricks probe still returned `FEATURE_DISABLED`, so the new cloud job was
not run. The seven-day results, daily/period coverage, cost reconciliation,
compute limits and pending approvals are in `measurement-week-report.md`.
The historical entries above remain an operations log, not the final gold.

