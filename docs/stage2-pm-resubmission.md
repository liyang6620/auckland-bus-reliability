# Stage 2 revised PM review package

Status: **review only**. No AWS apply, Databricks bundle deploy, job run, or
Volume cleanup has occurred for stage 2. The existing cloud job remains paused.

## Revised infrastructure plan

The restricted Project B deployer produced a fresh real Terraform plan from
the packaged code: **1 add / 2 change / 0 destroy**.

| Action | Project B resource | Change |
|---|---|---|
| Add | Event cursor parameter | Initially `CUTOVER_REQUIRED` |
| Update | Publisher Lambda | Package and environment; 512 to 1,024 MiB; 300-second timeout unchanged |
| Update | Publisher role policy | Project B raw-state checkpoint write and cursor read/write |

The raw lifecycle rule remains at **45 days with the existing rule name**.
Collector and publisher Schedulers, Budget Action, billing alarms, and all
other resources are unchanged. No resource outside Project B is referenced.
The cutover value after approval is `seed-at:2026112010`, which includes the
first measurement-week source hour without a nonexistent prior checkpoint.
The package and plan are stored only in ignored local build directories.

## Bundle draft

Five tasks remain bronze → silver → Lakeflow quality → gold → export, with a
daily UTC 00:20 schedule, 900-second hard timeout, one concurrent run, and
`PAUSED` status. The job parameter `gold_window_mode` defaults to `rolling`;
`fixed` targets 2026-11-20 10:12 through 2026-11-27 10:12 UTC. Gold uses a
disk-backed exact seven-day window and 5,000-row Delta batches. The export is
streamed to JSON followed by a version manifest; the hourly publisher fetches
the large JSON only when that version changes and publishes deterministic
gzip to the website. The local YAML parses, but remote bundle validation is
**unverified** because the local Databricks CLI has no active credentials.

## Acceptance evidence

- The prior 12-hour peak replay had identical old/new normalized gold hashes,
  26,956 groups, 92.48% fewer transferred rows and 94.76% fewer compressed
  bytes. The disk-backed adapter also reproduced that hash.
- The 30-hour backlog unit test drained in chronological order across multiple
  300-second invocations and matched the sequential checkpoint result. Tests
  cover upload failure, cutover seeding, and the unchanged-version skip.
- The D-drive Compose target ingested one real hour and then only the next
  hour on an incremental run. The rolling website export showed 35,492 groups,
  returned HTTP 200, and masked every insufficient group's delay and headway.
  The two-hour export was 19,732,147 bytes raw and 427,375 bytes gzip; local
  materialization took 49.59 seconds on the second run.
- The 9,972-source-snapshot audit found 19 feed timestamps 2–5 seconds before
  their capture-hour boundary, none beyond the permitted 120-second skew.
- The complete seven-day segmented replay and fixed-window materialization
  results are recorded below.

## Cost gate

For a steady 30-day month with 60-second collection, 45-day retention and a
1,024-MiB publisher, the conditional estimate is **US$0.827**, or **US$0.910
including 10% contingency**. It credits only long-term Lambda, CloudFront,
and AWS internet-egress allowances with Project B modeled usage below 10%.
S3, Scheduler and logs are charged in full. The no-allowance reference is
**US$1.935**, or **US$2.129 with contingency**. The tagged measurement-week
bill reported by the owner was **US$0.07**. The detailed service table and
assumptions are in `stage2-event-first-design.md`.

The steady-state estimate **fails the US$0.60 gate by US$0.310**. Keeping
45-day raw retention is required until the new flow processes the measurement
week and passes acceptance. Therefore this package is **not a request to
restart long-term collection**. A separate future 14-day retention proposal
is estimated at about US$0.520 with contingency, subject to its own PM review.
The existing US$1 Budget Action remains a delayed-billing backstop.

## Decisions required before deployment

1. Review the segmented seven-day parity and fixed-window runtime. The
   900-second Databricks cloud runtime remains
   unverified; the first supervised run must measure each task and local disk.
2. Decide whether to approve the 1/2/0 code-only AWS apply for one-time
   measurement-week processing while collection is stopped despite the
   steady-state cost-gate failure. Do not re-enable collection under 45-day
   retention as a long-term operation.
3. If approved, follow the staged sequence in the PM instruction, with PM
   confirmation after each step. No old Volume archive is deleted without a
   separate list and approval.

## Seven-day replay result

The D-drive replay completed **15/15 matching old/new gold hashes** across
the exact 168-hour report window. It touched 169 source-hour partitions to
include the 10:12 start and end boundaries. The old path decoded 98,938,542
stop updates; the compact event path emitted 7,476,842 event and eligibility
rows, **92.44% fewer**. Per-segment hashes match; a single old-path full-week
hash was not calculated because the old path requires a much larger in-memory
candidate set.

The disk-backed new path materialized the complete fixed window twice:
47,728 gold groups, identical SHA-256
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`.
Local runs took 285.6 and 268.6 seconds. The measured Python child process
peaked at 348.1 MiB working set; SQLite and its write-ahead log peaked at
2,266 MiB of D-drive temporary storage, which the script removed. The five
cloud tasks' total runtime and driver disk allowance remain **unverified**.
If the 900-second cap cannot be met, PM can choose daily compact group shards
with a seven-day merge, a report assembled from daily segments, or a bounded
batch outside Databricks. No alternative has been deployed.
