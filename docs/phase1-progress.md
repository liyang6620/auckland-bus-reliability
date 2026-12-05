# M1 progress and gates

Updated: 2026-11-20 (Pacific/Auckland)

## Completed

- Checkpoint A approved; ADR 0001 and ADR 0003 marked accepted.
- The AWS identity chain is complete: console-only Project-B bootstrap IAM user,
  computer passkey MFA, no access key, AWS CLI `aws login` short-term credentials, and
  successful assumption of the restricted `akl-bus-reliability-deployer` role. Root
  completed the account-level prerequisites and is signed out.
- Cost Anomaly Detection already has the AWS-managed account-wide all-services monitor.
  A Project-B-named daily email subscription exists with a US$0.01 anomaly threshold;
  the console lists its email recipient. This direct Cost Anomaly Detection email
  subscription has no confirmation-state or resend-confirmation control; it sends only
  when a qualifying anomaly is detected. Cost Anomaly subscriptions do not support
  project resource tags, so isolation is by the Project-B name and monitor association
  rather than a nonexistent subscription tag.
- The two owner-only account settings are enabled. The case-sensitive `Project` cost
  allocation tag was activated and visibly verified as `Active` on 2026-11-16.
- AWS CLI 2.40.2 is installed. `aws login` works for the bootstrap IAM user after the
  AWS-required `SignInLocalDevelopmentAccess` managed policy was attached. CloudShell
  environment creation was denied by the restricted role, so the selected no-access-key
  route is local `aws login`, followed by an in-memory STS assume-role.
- Local Git repository initialized on `main`; no GitHub remote exists.
- ADR 0004 records the dual-target architecture without overwriting ADR 0003.
- The tagged deny-first permissions policy and MFA-assumed role named with the Project-B
  prefix have been created. The role has the same policy attached and set as its
  permissions boundary. No access key was created.
- The bootstrap user has its assume-role path, AWS first-sign-in password support, and
  AWS's `SignInLocalDevelopmentAccess` policy required to mint short-lived CLI
  credentials. It has no access key and no business-resource permissions. The assumed
  deployer role carries the enforced boundary.
- Shared core, runtime selection, local/AWS-contract replay adapters, strict observed
  arrival state machine, coverage/headway aggregation, quality rules, and parser exist.
- Local Compose skeleton uses a disabled watched-collector profile, Spark/Delta
  `availableNow`, nginx on `127.0.0.1`, D-drive bind mounts, 1792 MiB Spark driver, and
  2560 MiB maximum aggregate container limits.
- `.dockerignore` excludes `.env`; core boundary and secret scans pass.
- Unit suite before the second-gate remediation was 18 passed; current results are
  recorded below. Ruff,
  core boundary check, sensitive-literal scan, Compose validation, and the containerized
  Spark/Delta `availableNow` run pass.
- Local nginx returns generated gold JSON on `127.0.0.1:8081`; the pre-existing service
  on port 8080 was left untouched. The earlier synthetic acceptance screenshot remains
  ignored build evidence; the tracked real-data evidence is listed below.
- Local and AWS-contract normalized gold SHA-256 values matched before and after the
  schema changes; the current replay result is recorded below.
- Terraform describes the isolated us-east-2 workload, us-east-1 email-only billing
  alarm, disabled-by-default schedules, two-layer stop guardrail, private S3 buckets,
  CloudFront, and SSM placeholders. `terraform validate` passes without an apply.
- A real restricted-role state-bootstrap plan was 5 add / 0 change / 0 destroy and was
  applied on 2026-11-16 under the PM's conditional approval. Targeted verification
  confirmed `us-east-2`, both required tags, all four public-access blocks, AES-256,
  and the TLS-only policy. PM then approved the real main-stack 46 add / 0 change /
  0 destroy plan. The main stack was applied on 2026-11-17; recovery details and live
  verification are recorded below. Both production schedules remain disabled.
- Collector, Files API/SQL publisher, idempotent shutdown Lambda, and the paused
  Databricks Asset Bundle job are deployed. The first real `availableNow` run
  succeeded. No recurring collection has started.
- The aggregate-only 60-minute strict-arrival validator completed 60/60 requests. It
  measured 80.51% confirmation among seen arrival events, 60.66% strict scheduled-window
  coverage, and a 24.39% never-captured stop share split into 0.99% absent-trip, 84.47%
  boundary, and 14.55% middle-skip shares of missing. Full service days must repeat it.
- An earlier supervised 30-minute real-AT local acceptance run completed the full
  `collector -> bronze -> silver -> gold -> nginx` path: 31/31 HTTP 200 snapshots,
  1,914 strict observed-arrival events, 4,048 eligible events, 47.28% event coverage,
  and 2,413 route/direction/stop gold groups. The pipeline used Structured Streaming
  `availableNow`, and the local data endpoint returned HTTP 200. The auditable eligible
  denominator is the union of static active-trip stops overlapping the window and
  feed-supplied stops for added/cross-service-day trips; 1,037 eligible events were
  realtime-only. The screenshot is
  [`docs/evidence/m1-local-real-data.png`](evidence/m1-local-real-data.png).
- Project bind mounts/caches and real-run data are on D. Docker Desktop's shared data
  VHDX remains on C as permitted; move it only if C free space falls below 30 GiB, using
  Docker's supported migration workflow.

## Main-stack second-gate remediation (2026-11-16)

### Delay-source investigation and decision

A new supervised 30-minute run completed 31/31 HTTP 200 captures from 22:14 through
22:44 NZDT. The resulting 8,514 silver events split as follows:

| Confirmation source | Count | p10 delay | Median delay | p90 delay | Negative share | Primary metric? |
|---|---:|---:|---:|---:|---:|---|
| Time elapsed (`arrival.time <= feed timestamp`) | 3,163 | -303 s | -17 s | 181 s | 56.09% | Yes, high confidence |
| Sequence advanced | 5,351 | -233 s | 3 s | 184 s | 48.65% | No, medium-confidence diagnostic only |

The sequence audit confirmed the suspected bias mechanism. At the last snapshot in
which a sequence-confirmed stop was present, **2,126 / 5,351 = 39.73%** of retained
arrival timestamps were still in the future. At the later confirmation snapshot,
327 / 5,351 = 6.11% were still in the future. Sequence advancement proves passage but
does not convert the retained pre-stop prediction into an actual arrival timestamp.
The gold calculation therefore excludes every `trip_update_passed_stop` / medium-
confidence event from primary delay and headway values, while retaining its count as
`low_confidence_count` for coverage diagnostics.

The remaining high-confidence distribution is centred near zero (median -17 seconds,
p10 -303, p90 181). Some individual AT-supplied `arrival.delay` values remain outliers;
they are source data-quality observations, not a timezone calculation. The pipeline
does not silently clamp them. The M1 measurement week must report and review their
rate before public claims.

### Static schedule, service date, and timezone verification

- GTFS times are parsed as unbounded service-day seconds, so `25:15:30` on a service
  date becomes 01:15:30 the following civil day while retaining the original service
  date. A unit test covers this conversion.
- Both the current and previous Auckland service dates are considered, using
  `Pacific/Auckland` (UTC+13 in this run), before conversion to UTC epoch seconds.
- The supplied static feed contains 9,607 stop-time rows at 24:00 or later.
- All 8,514 observed events were found in static GTFS. 8,420 matched the realtime-
  derived scheduled epoch exactly; the remaining rounding differences were at most
  one second. This rules out a service-day/timezone offset as the cause of the broadly
  negative values.

### Three manual bronze -> silver -> gold traces

The complete machine-readable traces, including sampled bronze updates, confirmation
timestamps, static schedule checks, silver provenance, and affected gold groups, are
in the ignored `work/phase1-real-run-diagnostics.json`. Manual review produced:

| Trip | Route short name | Bronze snapshots / updates | Silver total (elapsed / sequence) | Primary trip delay median / p90 | Gold groups |
|---|---|---|---|---:|---:|
| `1095-19519-80100-2-c84c65bd` | 195 | 31 / 1,045 | 52 (12 / 40) | -132.5 / 20.3 s | 52 |
| `1011-98208-80100-2-dbe1e15e` | 982 | 30 / 880 | 49 (6 / 43) | -39 / 51 s | 49 |
| `1155-71203-79380-2-86eae6f0` | 712 | 31 / 701 | 48 (9 / 39) | -79 / -10 s | 48 |

For each trace, bronze retained all predictions and identity fields; silver recorded
the confirmation source/confidence and preserved the source delay; each inspected
static schedule differed by zero seconds. Gold grouped by route/direction/stop, used
only elapsed/high-confidence rows in delay and headway, and counted sequence rows
separately. For example, route 712 sequence 15 was elapsed/high confidence at -6 s,
whereas sequence 16 was sequence-confirmed/medium at -1 s and was excluded from the
primary numerator.

### Public output and local acceptance

- Gold and the website now use static GTFS `route_short_name` and `stop_name`; the
  7,556 exported groups contain no unknown display names.
- 350 groups met the temporary local threshold. All 7,206 insufficient groups show
  `insufficient observed data`, retain counts/coverage, and have all four delay/headway
  values set to null. Verification found zero masking failures.
- Corrected real-data screenshot:
  [`docs/evidence/m1-local-real-data-corrected.png`](evidence/m1-local-real-data-corrected.png).
- Explicit masked-row screenshot:
  [`docs/evidence/m1-local-insufficient-masked.png`](evidence/m1-local-insufficient-masked.png).
- The guardrail tests now independently cover reserved concurrency zero, disabling
  both schedules, an already-stopped idempotent invocation, and a repeated trigger
  that performs no additional writes.
- Unit suite: 27 passed; shared-core coverage remains above the 80% CI floor. Ruff,
  core dependency boundary, sensitive-literal scan, Compose validation, Terraform
  formatting/validation, and local/AWS-contract replay all pass. The normalized replay
  hashes match.

### Real restricted-role main-stack plan and apply

A fresh authenticated plan was generated with AWS CLI `aws login` credentials followed
by the restricted Project-B assumed role. It is **46 add / 0 change / 0 destroy**. The
26 taggable planned resources all have `Project=akl-bus-reliability` and
`ManagedBy=terraform`; both schedules are `DISABLED`. Providers are limited to
`us-east-2` workload resources and the `us-east-1` billing-only path. There is no
disallowed-region literal, remote-state reference, import, or Migration dependency.
PM approved that exact plan. Before apply, it was regenerated with the same result and
both schedules still disabled. The initial apply was interrupted after a subset of
resources had been written. No schedule was enabled. Two recovery findings were fixed:

- Terraform refresh needed the global-resource forms of the read-only
  `logs:DescribeLogGroups` and `ssm:DescribeParameters` actions. Only those two reads
  were added to the restricted boundary.
- This account cannot reserve one concurrent execution on each workload Lambda while
  preserving AWS's required ten unreserved executions. The normal-state reservations
  were removed; the shutdown Lambda still sets both functions to reserved concurrency
  zero. Recovery removes that zero reservation instead of restoring one.

CloudFront OAC creation also required a create-only exception because that API does not
accept request tags. Distribution creation still requires the case-sensitive
`Project=akl-bus-reliability` request tag; OAC reads and the initial Project tag are
separately limited; subsequent CloudFront mutation remains resource-tag constrained.
Each recovery apply had its own plan summary before execution. The final verification
plan returned **No changes**.

The plan added exactly one CloudWatch metric alarm. The restricted role and bootstrap
user both correctly lack account-wide `cloudwatch:DescribeAlarms`; the prohibition on
reading other regions also prevents an independent all-account inventory. Therefore
the requested final all-account `<= 10` count is **not verified** rather than guessed.
PM independently verified the account total as four alarms: three Migration alarms and
one Project-B alarm. Project B did not enumerate or access Migration resources.

## AWS apply verification and guardrail rehearsal (2026-11-17)

- Final Terraform refresh: **No changes**.
- All 26 taggable state resources have `Project=akl-bus-reliability` and
  `ManagedBy=terraform`.
- The live Budget filter is exactly `user:Project$akl-bus-reliability`.
- The one automatic Budget Action targets exactly the Project-B collector and publisher
  execution roles; it has no non-Project-B target.
- Both live Scheduler schedules are `DISABLED`.
- Three runtime secrets are SSM Standard `SecureString`; the publisher cursor is a
  non-secret `String`. Values were seeded through short-lived assumed-role credentials
  without printing them.
- Two SNS email subscriptions were created and are pending owner confirmation: the
  us-east-2 stop-topic owner copy and the us-east-1 email-only billing alarm topic. The
  Lambda subscription requires no email confirmation.

Layer 1 was exercised by publishing a test message to the real stop topic. Both
workload Lambdas converged to reserved concurrency zero and both schedules remained
disabled. Removing the two zero reservations restored normal manual-invocation
availability; the schedules remained disabled. A repeated invocation is idempotent in
the unit suite.

The automatic Budget Action is `AUTOMATIC` and `STANDBY`. AWS rejects
`ExecuteBudgetAction` while an automatic action is still in `STANDBY`, so the actual
threshold-triggered Budgets orchestration cannot be forced before billing reaches the
threshold. Its exact deny-all policy and two-role definition were instead rehearsed by
attaching that policy to those two listed roles, verifying both attachments and the
Project-B-only scope, then detaching both. This proves the IAM effect and recovery but
does **not** claim that the locked pre-threshold Budgets execution API ran. Billing data
is delayed, so neither layer guarantees an exact stop at US$1.

## Cloud and Databricks end-to-end trial (2026-11-17)

The production schedules stayed disabled throughout. Three manual collector Lambda
invocations fetched real AT protobuf snapshots successfully and wrote three raw S3
objects (222,348 compressed bytes total). A completed-hour test copy let the publisher
exercise the hourly path without waiting for a clock boundary.

The dedicated Databricks runtime service principal uses OAuth M2M with a 90-day secret,
workspace and SQL access, Files API read/write on only the project Volume, and SELECT
on only the project gold table. The actual Free Edition layout uses catalog `workspace`
with Project-B landing, bronze, silver, and gold schemas. The Files API upload and
read-back succeeded. The Asset Bundle validated and deployed with its schedule paused;
the serverless environment requires client channel `2` in this workspace. Its first
manual `availableNow` run terminated successfully and produced **1,763 bronze rows**
from the three real snapshots.

The publisher then completed its SQL Statement Execution request, atomically wrote the
public metrics object, and returned success. The trial gold table intentionally had no
metric rows, so the published JSON is the valid empty array rather than fabricated
statistics. CloudFront returned HTTP 200 for both the site and metrics JSON. Evidence:
[`docs/evidence/m1-cloudfront-e2e.png`](evidence/m1-cloudfront-e2e.png).

After recording the evidence, the six S3 trial objects and the trial Volume raw,
checkpoint, and probe paths were removed, the bronze test table was truncated, and the
publisher cursor was restored to `not-started`. Persistent infrastructure, the paused
job, empty project schemas/tables, and the public empty metrics result remain ready for
the approved measurement week.

## M2 backlog

M2 implementation began with the approved measurement week. The Asset Bundle now
defines a multi-task chain scheduled at UTC 00:20, 06:20, 12:20, and 18:20:

1. Auto Loader `availableNow` reads the merged hourly archive into retained bronze;
2. the shared core rebuilds deduplicated observed-arrival silver, including source,
   confidence, service-day identity, and the static GTFS SHA-256 version;
3. a serverless Lakeflow pipeline applies expectations for identity, direction,
   sequence, confidence, and the high-confidence/elapsed-time invariant;
4. gold groups by route, direction, stop, and Auckland local time period, computing
   coverage, sample count, delay, and headway from high-confidence events only;
5. the publication task fails closed on invalid coverage, counts, or headways, masks
   insufficient groups, and atomically replaces the Volume JSON export; the AWS
   publisher reads only that file through Files API before replacing the public JSON.

The same shared core remains free of Spark, Databricks, and AWS imports. Local/AWS
contract replay hashes match after the schema extension. Static configuration includes
the current AT GTFS hash, route short names, stop names, dominant direction headsigns,
platform codes, and service-day plan events. The website now distinguishes same-name
stops with direction and platform when available, and explains early terminal arrivals.
The first real cloud silver/gold result and screenshot remain pending compute recovery.

The SQL-free repair was applied on 2026-11-21 with a restricted-role Terraform plan of
**0 add / 1 change / 0 destroy**. The sole change was the publisher Lambda; its SQL
Statement API path and warehouse/statement environment variables were removed. The
Databricks prod Bundle validates with the four-times-daily schedule but will not be
deployed, and the dev duplicate will not be deleted, until the once-daily compute probe
confirms recovery. CloudWatch metric permission expansion was cancelled: daily
collector availability is derived from S3 raw objects divided by 1,440 per UTC date,
and runtime p95 is explicitly the M0 value of 4.442 s, not a cloud remeasurement.

The measurement-week cloud stop no longer depends on a local Codex automation. Both
EventBridge Scheduler resources have a Terraform-managed `end_date` of 2026-11-27
10:12 UTC (23:12 NZDT). The local monitor is catch-up only: on each actual run it fills
every missing day from historical AWS and Databricks records; an offline computer is
not an anomaly. The one-time 00:35 local acceptance task was deleted and the same
acceptance procedure will be run manually the next time the owner opens Codex. No
keep-awake or sleep-prevention mechanism is configured.

### First cloud silver/gold acceptance attempt (2026-11-21)

The five-task job was invoked manually after confirming 21 real hourly archives in the
UC Volume. Databricks rejected the run before task startup because new runs for the
Free Edition organization were temporarily disabled; SQL Warehouse statements were
also unavailable. This is recorded as the first compute-quota rejection. Job settings
remain unpaused and contain the expected bronze, silver-stage, Lakeflow expectations,
gold, and publish tasks, but no measurement-week job run exists. Consequently there is
no accepted cloud silver/gold result or real-data CloudFront screenshot yet. The public
page itself returns HTTP 200 with its required labels and explanation, while its metric
array remains empty.

To keep the blocked compute layer from exhausting Volume storage, the publisher now
defers uploads once landing raw reaches 750 MiB and leaves the cursor unchanged. S3 raw
retention is 10 days so all measurement-week snapshots remain available for recovery
and backfill. The exact restricted-role plan was **0 add / 2 change / 0 destroy**, and
the apply completed with those totals. The next acceptance attempt must begin by
checking whether Free Edition permits a run, then execute the same five-task chain and
verify real table counts, expectations, normalized replay output, public masking, and
the required screenshot.

## Measurement week — started 2026-11-20

- Collection frequency: one combined feed request every **60 seconds**.
- Duration: **7 consecutive days**, from 2026-11-20 23:12 to 2026-11-27 23:12 NZDT.
- Daily cost record: tagged Cost Explorer actual and forecast where available, the
  account billing signal, request/storage counters, and a shadow estimate from observed
  object sizes and request counts. Each entry will state that AWS billing is delayed.
- Operational stop threshold: keep the Project-B schedules disabled or disable them
  immediately when actual or projected Project-B cost reaches **US$0.60**, tag coverage
  becomes incomplete, or the daily reconciliation is unexplained. The separate US$1
  Budget is a delayed last-resort automatic stop, not the operational target.

PM conditionally approved the run and the owner confirmed both replacement SNS email
subscriptions. AWS API checks confirmed both subscriptions before enablement. The
restricted-role plan was **0 add / 2 change / 0 destroy**, containing only collector and
publisher `DISABLED -> ENABLED` updates. Apply completed with the same totals and both
live schedules were verified `ENABLED`. The first eight compressed raw objects arrived
successfully. Daily monitoring is recorded in
[`docs/measurement-week.md`](measurement-week.md). Every future Terraform apply or
destroy still requires its own plan summary first.

