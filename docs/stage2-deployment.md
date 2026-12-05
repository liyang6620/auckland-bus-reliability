# Stage 2 supervised deployment record

## 2026-12-02: approved AWS apply

The PM approved the one-time measurement-week AWS plan in
`stage2-pm-resubmission.md`. A fresh plan under the restricted Project B role
was **1 add / 2 change / 0 destroy**, matching the approved actions:

| Action | Resource | Verified change |
|---|---|---|
| Add | Event cursor parameter | Initial value `CUTOVER_REQUIRED` |
| Update | Publisher Lambda | Package updated; 512 to 1,024 MiB; 300-second timeout retained |
| Update | Publisher role policy | State checkpoint and event cursor access |

The saved plan was applied using the restricted role. Terraform reported
**1 added / 2 changed / 0 destroyed**. No lifecycle, Scheduler, collector,
Budget Action, or website resource was changed. Long-term collection remains
stopped. The legacy Databricks prod job and the 22 old Volume archives remain
untouched pending the later supervised steps.

## Next gate

Seed the event cursor at the first measurement-week hour, then invoke the
publisher manually. Stop immediately on any cloud/local event hash mismatch,
an hour over 120 seconds, memory above 700 MiB, or Volume above 700 MiB.
Record each hour's result before advancing to the next step.

## 2026-12-02: first supervised invocation stopped

The event cursor was set to `seed-at:2026112010` after confirming it still
held `CUTOVER_REQUIRED`. Before the invocation, the Project B Volume held
454,730,566 bytes in 22 old raw archives. One manual publisher invocation
returned a Lambda function error, so no further invocation was made.

Read-only follow-up found the cursor at **2026112017**. The eight committed
event files for UTC hours 10:00 through 17:00 on November 20 each matched
the corresponding D-drive replay file byte-for-byte by SHA-256. The 18:00
final event file was also present and matched its local hash. For that ninth
hour, the function failed on the temporary-file `DELETE` request with HTTP
404, before writing the tracker checkpoint and advancing the cursor. Thus the
18:00 final file is a verified partial commit and must be reconciled on a
supervised retry after PM review. The Volume then contained **457,403,352
bytes** across 31 files, below the 700-MiB stop line. The Lambda report tail
showed **144 MiB maximum memory**, below the 700-MiB stop line.

The invocation returned an error rather than its normal `hour_results`, so
individual cloud hour durations were **not captured**. No evidence indicates
an individual hour exceeded 120 seconds, but that threshold cannot be
certified for this invocation. The failure point is the temporary upload
cleanup, not a cloud/local event hash mismatch. The proposed code fix is to
treat HTTP 404 on that cleanup as an already-removed temporary file, while
retaining the verified final-file hash gate before checkpoint and cursor.
The cutover stopped at that point, and Databricks recovery was not probed in
that run.

## 2026-12-02: approved cleanup fix deployed

The publisher now treats HTTP 404 when deleting the verified temporary event
file as already removed; every other cleanup error still stops the invocation.
Final event-file SHA-256 verification remains before the tracker checkpoint
and event cursor commit. Each completed source hour prints its own JSON log
with source hour, elapsed seconds, snapshot count, event bytes and upload
status. Tests cover both the 404 cleanup and retrying an already-present
verified final file without a checkpoint. The full test suite, Ruff and the
sensitive-literal scan passed.

A fresh restricted-role Terraform plan was **0 add / 1 change / 0 destroy**.
Only the publisher Lambda package hash changed; memory remained 1,024 MiB and
timeout 300 seconds. The saved plan was applied with the same **0/1/0** result.
No other AWS resource was changed. The next supervised invocation must first
commit the verified 18:00 file as `uploaded=false` before processing later
hours.

## 2026-12-02: supervised continuation paused for invocation ambiguity

The next manual AWS CLI `lambda invoke` returned a **client read timeout**.
CloudWatch subsequently showed that the AWS CLI had automatically retried
the synchronous invocation at approximately one-minute intervals. This
created overlapping Lambda executions. Read-only logs showed the same pattern
for the previous invocation: one execution failed on temporary cleanup and
another completed nine hours. The prior retry had already advanced the cursor
past 18:00 before the patched invocation began. Therefore the requested
first-patched-run proof of `2026112018` with `uploaded=false` **cannot be
established** from the new per-hour logs. The 18:00 final file still matches
the local SHA-256, and the cursor's later value implies its checkpoint was
committed in sequence, but its individual cloud duration is unavailable.

The patched invocation's CLI retries logged completed hours through
`2026112102`. Duplicate processing attempts reported `uploaded=false` for
several already-present hours. Read-only Files API checks found that every
final event file from `2026112018` through `2026112102` matched its D-drive
counterpart byte-for-byte. The latest observed cursor was `2026112102`, about
17 of the planned 168 source hours from the cutover start. The Volume held
**465,917,855 bytes** across 39 files, below 700 MiB. The largest reported
Lambda memory among these overlapping executions was **233 MiB**. Logged
individual hour durations for 19:00 through the latest hour were at most
**36.8 seconds**, below 120 seconds. The 18:00 duration remains unverified.

The client timeout and automatic retries prevented a reliable single-call
result and violated the intended one-invocation-at-a-time supervision. No
further publisher call was made. Any later invocation helper must disable AWS
CLI automatic retries and set a read timeout beyond the Lambda's 300-second
limit. This change requires a new supervised run decision; the remaining
hours, Databricks recovery check and bundle deployment are **not started**.

## 2026-12-02: new final-report direction and compute probe

The owner replaced the earlier open PM instructions. The measurement-week
report is the final deliverable; long-term collection is not being resumed.
The proposed 14-day raw retention and publisher reserved concurrency are
optional and **not enabled**. No cost-related Terraform change or data
deletion is authorized by this direction.

One newly created, one-time serverless notebook whose only statement is
`print('ok')` was submitted through the Jobs API. Submission returned HTTP
404 `FEATURE_DISABLED`; no compute run was started. This is the single
Databricks recovery probe for 2026-12-02 NZDT. The next probe is no earlier
than 2026-12-03 NZDT. The prod job remains paused; no SQL warehouse was used.

## 2026-12-02: event backfill milestone

A committed single-attempt CLI helper now uses `AWS_MAX_ATTEMPTS=1` and a
360-second read timeout. It invokes the Project B publisher sequentially;
after every successful response it verifies cursor advancement, all returned
source-hour durations, Lambda peak memory, Volume usage, and each cloud event
file's SHA-256 against the D-drive replay before another invocation begins.
An ambiguous response stops the helper for read-only reconciliation. The
same rule was added to `AGENTS.md` for AWS CLI calls that may exceed 60
seconds.

The helper reached cursor `2026112710`, the last touched source-hour
partition. The report window is exactly 168 hours, from 2026-11-20 10:12
through 2026-11-27 10:12 UTC; it touches 169 hourly partitions at its two
partial boundaries. The earlier overlapping CLI calls had committed hours
through `2026112102`. The new supervised sequence logged 152 further hours
across 38 successful invocations, with no ambiguous response or automatic
retry. For those 152 hours, maximum observed processing time was **67.456
seconds** and maximum Lambda memory was **519 MiB**. The final Volume held
**599,284,980 bytes**, below the 700-MiB stop threshold. The earlier 18:00
hour lacks an individual duration because its commit predated per-hour logs;
its event file and checkpoint were nevertheless verified. The historical
overlap is described above and is not counted as a supervised invocation.

Before any Databricks ingestion, a separate full pass fetched all **169**
cloud event files and compared their SHA-256 digests to the D-drive replay;
**169/169 matched**. The final cloud tracker checkpoint and the local replay
tracker state also contained identical decompressed JSON, with canonical
SHA-256 `21aa7c414fce016199a9b6ed4a43665b9c4ec35ca1f314318e2936954a7d278e`.
The 22 old raw archives were not deleted. The prod Databricks job remains
paused because today's one-time minimal compute probe returned
`FEATURE_DISABLED`.

## 2026-12-02: final local fixed-window materialization

With the owner attending, the D-drive disk-backed target read the 169
previously verified event files and materialized the exact 2026-11-20 10:12
through 2026-11-27 10:12 UTC fixed window. It produced **47,728** gold groups
and normalized SHA-256
`7ca12246cb7dcd54fb33862b478116d082402f074802954533f563930772b38e`,
identical to both earlier local fixed-window runs. The output contains 36,346
groups marked `insufficient observed data`; all four public delay/headway
fields are null in every one. The JSON export is 26,892,248 bytes. This
attended rerun took 1,061.36 seconds on the current host, with observed Python
working set around 350 MiB and SQLite temporary data on D. C-drive free space
remained above 66 GiB. The local export and manifest are retained in the
git-ignored D-drive data directory for publication; the SQLite temporary
database was removed after completion. Databricks did not run this materialization.

The local JSON and its version manifest were uploaded through the Databricks
Files API to the Project B Volume `exports/` path, with the manifest committed
last. Both objects were read back and byte/digest verified before publication.
One restricted-role publisher invocation processed **zero** new source hours
and reported a new gold publication. The public CloudFront HTML and metrics
both returned HTTP 200; the metrics contain 47,728 groups, 36,346 masked
groups, and no visible delay or headway values in masked rows. The site now
states that the measurement-week result came from the local target using 169
verified event files and that the Databricks cloud job did not produce it.
The site HTML was uploaded directly as content under the approved publication
step; Terraform configuration and cost settings were not changed. A later
Terraform plan must account for the site's updated content hash before apply.
The HTML was subsequently corrected to derive its summary from the current
metrics file only; an older `summary.json` is no longer read. The refreshed
public page and metrics both returned HTTP 200, with the same 47,728 groups
and 36,346 masked groups. This HTML-only sync did not invoke the publisher.

## 2026-12-03 NZDT: single compute recovery probe

A single newly submitted one-time serverless task containing only
`print('ok')` again returned `FEATURE_DISABLED` before compute started.
The daily probe helper writes a git-ignored attempt marker before submission,
so this date cannot be retried accidentally. The prod job remains PAUSED;
no SQL warehouse was used. The next approved probe date is 2026-12-04 NZDT.
