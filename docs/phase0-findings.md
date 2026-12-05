# M0 feasibility findings

Status date: 2026-11-15 (Pacific/Auckland)  
Scope: M0 feasibility evidence; no AWS resource created  
Checkpoint A status: **approved; M1 preconditions and local implementation underway**

## Evidence labels

- **实测**: requested or executed from this machine/workspace.
- **官方文档**: supported by a first-party AT, Databricks, or AWS page.
- **估算**: calculated from an explicit measured input and stated workload assumption.
- **未验证**: not established by the available account, test window, or official material.

Credentials are present only in the ignored `.env`. Tests never print the AT key or
Databricks token, and evidence files contain metadata rather than response bodies or
headers. No AWS or GitHub resource has been created.

After producing the supervised summary and cadence/interpolation analysis, the
606,951,058-byte derived `events.jsonl` was deleted. Retained evidence is the 582 KB
snapshot metadata, 6 KB sampler summary, run log, and 4 KB cadence analysis. `work` plus
`tmp` totals 136.83 MiB, below the 1 GB limit. This cleanup is **实测**.

## Executive conclusion

The recommended M0 architecture is:

1. EventBridge Scheduler invokes a non-VPC collector Lambda every 60 seconds.
2. The collector requests the AT Realtime Compat Combined Feed as protobuf, gzip
   compresses the unchanged response, and writes it to S3 with three-day retention.
3. An hourly publisher Lambda reads the completed hour, merges its snapshots, and
   uploads one deterministic file to a Unity Catalog Volume through the Files API.
4. A serverless Databricks Job uses Auto Loader `availableNow` to process the Volume.
5. Gold output is fetched through the SQL Statement Execution API and published to an
   S3 origin behind CloudFront.

This path is technically feasible in the tested Free Edition workspace. DNS resolves
the workspace through `ohio.cloud.databricks.com` to an AWS ELB in `us-east-2`.
Collector/publisher Lambda, raw S3, and the website bucket therefore use `us-east-2`;
the one required `EstimatedCharges` billing alarm stays in `us-east-1`.

The afternoon/early-evening window measured **552,109 bytes p95 gzip protobuf size**,
equivalent to about **23.851 GB per 30-day month** at 60-second cadence; the maximum-size
sensitivity is 24.271 GB. AWS officially includes the
first 100 GB/month of internet data transfer out, aggregated across services and
regions except China and GovCloud. Because the Databricks URL is a third-party public
endpoint, AWS does not document it as one of Lambda's free same-Region service paths.
The budget therefore treats the push conservatively as standard EC2 internet data
transfer out, eligible for the shared 100 GB allowance, rather than claiming it is
unconditionally free.

Using the afternoon/early-evening protobuf p95 latency and p95/max snapshot sizes, the
accepted monthly estimate is approximately **US$0.40 including 10% contingency** with the published Lambda
always-free allowance available. Without that allowance, 2/5/10-second collector
duration sensitivity is approximately **US$0.66 / US$0.96 / US$1.45** per month after
10% contingency. This is based on limited windows, not a full-day distribution.

The final supervised sample completed 120/120 requests at exactly 60-second cadence.
It proves that Trip Updates support stop-level delay and same-route/same-stop headway,
but also measures only **24.08% planned-stop delay coverage per snapshot** and **13.50%
first-stop departure-delay coverage per snapshot**. A 30-second cadence would double
AWS collection volume and raise expected monthly cost from about US$0.40 to **US$0.79**,
while an empirical downsampling bound suggests no more than **0.87 percentage point**
additional unique stop-event coverage over a two-hour window. Keep 60 seconds.

Primary product metrics are therefore changed to **observed stop-arrival delay** and
**observed headway**, always accompanied by eligible/observed counts and coverage.
First-stop departure punctuality and AT's endpoint definition remain secondary
benchmarks, not the headline network KPI.

Direct Databricks access to arbitrary S3 is not recommended. A serverless Spark read
of a public S3 test object returned HTTP 403, there are no user-configured storage
credentials, and Free Edition officially does not support custom workspace storage
locations. Testing the owner's private bucket would require AWS IAM/storage resources,
which M0 explicitly forbids.

## 1. AT data sources

### 1.1 Realtime Compat API

| Item | Finding | Evidence |
|---|---|---|
| Product | Public Transport Dev | Owner confirmation + **实测** authenticated requests |
| Combined Feed | `https://api.at.govt.nz/realtime/legacy/` | **实测**, HTTP 200 |
| Authentication | `Ocp-Apim-Subscription-Key` header; portal also documents `subscription-key` query parameter | **官方文档**, AT developer portal |
| Quota | 600 requests/minute and 35,000/week | **官方文档**, product page |
| Serialization | JSON; request protobuf with `Accept: application/x-protobuf`, observed response `Content-Type: application/protobuf` | **实测** |
| Feed cadence | At least every 30 seconds | **官方文档**, AT Realtime API guide |
| Differential updates | Not supported; each response is a full snapshot | **官方文档** |
| Combined content | Vehicle Positions, Trip Updates, and Service Alerts | **实测** JSON entity classification |

One production request every 60 seconds uses 10,080 calls/week, leaving 24,920 calls
for retries and diagnostics. A 30-second design would use 20,160 calls/week and remain
inside the 35,000 limit, but its measured marginal value does not justify the doubled
storage/request volume. Production will request protobuf only.

### 1.2 Authenticated measurements

Probe time: 2026-11-12 14:17-14:20 NZDT. This is an off-peak, three-snapshot probe,
not the final daily distribution.

| Format | Successful calls | Mean raw bytes | Mean gzip bytes | Mean latency | p50 / p95 | Error rate | Evidence |
|---|---:|---:|---:|---:|---:|---:|---|
| JSON | 3/3 | 1,585,179 | 216,912 | 2,008 ms | 2,043 / 2,515 ms | 0% | **实测** |
| protobuf | 3/3 | 1,221,745 | 411,479 | 2,797 ms | 2,930 / 4,080 ms | 0% | **实测** |

The measured gzip protobuf reduction is 66.3% from the protobuf wire size. Gzipped
JSON is smaller, which required a parity check before retaining the protobuf decision.

At 2026-11-12 23:52 NZDT, one JSON and one protobuf response were fetched 1.76 seconds
apart in the same minute and decoded with `gtfs-realtime-bindings`. Both returned HTTP
200. Vehicle Position entity IDs and vehicle IDs matched 982/982; alert IDs matched
183/183; both had positions for all 982 vehicles and 603 alert informed entities.
The feed timestamps differed by one second. JSON had 720 Trip Updates and protobuf 742;
717 Trip Update IDs overlapped (Jaccard 0.9676). The difference is consistent with a
live feed changing between sequential requests, not a missing entity type or key field.
JSON was 820,644 bytes raw / 114,645 gzip; protobuf was 441,139 raw / 147,286 gzip.
The formats are materially equivalent for this use, so production continues with
protobuf as the canonical GTFS-Realtime representation. Evidence:
`work/m0-evidence/at-format-parity-2026-11-12.json` (**实测**).

A corrected JSON shape probe observed 3,719 entities: 1,858 Vehicle Positions, 1,665
Trip Updates, and 196 alerts. Vehicle Position entities contain a vehicle descriptor
but no trip descriptor in this Combined Feed response; Trip Updates contain trip IDs.
This is **实测** and will influence later matching logic, not the M0 collector.

| Window | Status | Calls / evidence |
|---|---|---|
| Short probe | Complete | 3 JSON + 3 protobuf, metadata only (**实测**) |
| Afternoon/early evening | Complete | 452 records: 226 JSON and 226 protobuf calls, 2026-11-12 14:24-18:09 NZDT; preserved unchanged |
| Night | Complete | 28 protobuf records, 2026-11-12 23:44 through 2026-11-13 00:11 NZDT; project manager stopped the process and data was preserved |
| Supervised feasibility sample | Complete | 120/120 protobuf calls, 2026-11-15 12:38-14:37 NZDT; 0 errors; 60.000 s mean interval (**实测**) |

These windows do **not** cover the morning peak or a full day. They must not be described
as a 24-hour sample. Full-day and multi-day distributions move to the first guarded M1
AWS measurement week after Checkpoint A and guardrail rehearsal.

The supervised sample measured 1.462 s mean latency, 1.173 s p50, 2.433 s p95, and
3.383 s maximum. Raw protobuf averaged 1,011,068 bytes; gzip averaged 338,512 bytes
(p95 352,475; maximum 354,961). The older afternoon/early-evening p95 of 552,109 bytes
remains the conservative AWS cost input.

### 1.3 Vehicle-to-trip matching feasibility

Across the supervised sample, **97.50%** of Trip Update vehicle IDs appeared in Vehicle
Positions. Mode-level reverse matching was 97.09% for bus and 100% for ferry and rail.
The opposite ratio was only 45.99% because each snapshot contained about 1,526 unique
Vehicle Position IDs but only 737 unique Trip Update vehicle IDs. Per the project-manager
decision, **the extra Vehicle Positions are vehicles not on a trip** (“多出来的是不在班次上的车”).
They remain useful for map/geometry validation but do not enter trip punctuality metrics.
This classification is not a cancellation signal.

### 1.4 Coverage, cadence, and interpolation decision

The 120-snapshot sample contained 1,324,729 stop-time updates. Arrival delay/time was
present on 94.56% of supplied updates and departure delay/time on 92.92%. The limitation
is feed breadth: supplied delay events covered **1,296,170 / 5,383,820 = 24.08%** of
planned stops for matched trip updates. First-stop departure delay covered
**25,179 / 186,537 = 13.50%** of matched trip updates. These are **实测** per-snapshot
coverage ratios and must appear beside every public reliability result.

Polling faster does not change what one Combined Feed snapshot contains. To estimate
capture-frequency effects, the 120 snapshots were downsampled by phase:

| Cadence | Mean unique `trip_id + stop_sequence` captured | Coverage of 86,002-stop two-hour universe | Evidence |
|---|---:|---:|---|
| 120 s | 52,460 | 61.00% | **实测 counterfactual** |
| 60 s | 53,212 | 61.87% | **实测** |
| 30 s | at most about 53,964 | at most about 62.75% | **估算 upper bound** |

The measured 120-to-60-second gain is 752 unique events, or **0.87 percentage point**.
Assuming diminishing returns, the 60-to-30-second gain should be no larger. First-stop
presence is more transient: its two-hour unique-trip coverage was 39.51% at 120 seconds
and 48.29% at 60 seconds; applying the same absolute-gain upper-bound method gives at
most 57.06% at 30 seconds. That still does not make first-stop departure a suitable
primary KPI, and the 13.50% per-snapshot delay-field ratio does not double.

Same-trip interpolation was also tested against static GTFS. Across all 120 snapshots,
there were **zero missing planned stops bracketed by two observed stops**. Supplied
Trip Update sequences were contiguous; missing stops were leading/trailing. Linear
interpolation therefore adds 0 percentage points. Extrapolating beyond the observed
range is not accepted as an observed arrival and may be shown only as a separately
labelled low-confidence estimate in later research. Detailed evidence:
`work/m0-evidence/at-supervised-20261115-1238.cadence-analysis.json` (**实测 + 估算**).

### 1.5 Primary metric definitions after M0

#### Strict “observed arrival” rule

A Trip Update timestamp is a prediction until there is evidence that the vehicle has
already passed the stop. A stop event becomes an **observed arrival** only when at least
one of these conditions is true:

1. the stop update carries an arrival delay/time and `arrival.time <= feed.header.timestamp`;
2. a later snapshot for the same `trip_id` advances to a greater `stop_sequence`, so
   passage is confirmed but the retained arrival value remains the last pre-stop
   prediction.

Future arrival times (`arrival.time > feed.header.timestamp`) remain predictions. They
may be retained in bronze for diagnostics, but they never enter stop-arrival delay,
headway, punctuality, or gold reliability aggregates. An event finalized by sequence
advance records the last valid value before disappearance, the confirmation snapshot,
source `trip_update_passed_stop`, and medium confidence. M1 validation found this does
not prove the retained timestamp is an actual arrival, so these rows remain diagnostic
silver evidence and are excluded from the primary delay/headway numerator. A
timestamp-confirmed event records source `trip_update_time_elapsed` and high
confidence. Events satisfying neither condition are `predicted` or `unobserved`, not
late/on-time observations.

The retained 120-line `snapshots.jsonl` proves that feed timestamps, arrival fields,
stop sequences, and required aggregate counts exist, but it intentionally contains no
trip/stop identifiers or per-event times. After the previously requested deletion of
the 607 MB derived-event file, it cannot by itself recompute the temporal comparison.
A replacement validator therefore writes only aggregate counts—no raw response or IDs—
and is used to measure the strict observed-event share before M1 starts. This limitation
and replacement evidence are explicit rather than treating predictions as observations.

The replacement aggregate-only validator then ran for 60 minutes at 60-second cadence
from 20:55 to 21:55 NZDT and completed **60/60 HTTP 200 requests** (**实测**). It retained
no payload, trip ID, or stop ID. Results:

- 20,075 unique arrival+delay events appeared in at least one snapshot;
- 5,939 were confirmed because `arrival.time <= feed.header.timestamp`;
- 14,722 were confirmed when a later snapshot advanced beyond the stop sequence;
- the union was **16,163 / 20,075 = 80.51%** of seen arrival events (the two evidence
  sources overlap, so their counts must not be added);
- strict observed events matched **60.66%** of the 25,338-stop scheduled-window
  universe. Future-only predictions are excluded from this numerator.

For the requested “never captured” split, the same run measured **6,180 / 25,338 =
24.39%** scheduled stops with no arrival+delay record. This one-hour, precisely defined
universe did **not** reproduce the earlier approximate 38% two-hour unique-capture gap;
the figures use different windows and denominators and must not be blended. The 6,180
missing stops partition as follows (**实测**):

| Missing class | Count | Share of missing | Share of universe |
|---|---:|---:|---:|
| Trip completely absent from the realtime feed | 61 | 0.99% | 0.24% |
| Window boundary: planned stop lies before/after the observed sequence range | 5,220 | 84.47% | 20.60% |
| Middle sequence skipped inside an observed trip range | 899 | 14.55% | 3.55% |

The scheduled-window universe is all stops on active GTFS trips whose trip interval
overlaps the supervised hour. This deliberately exposes boundary effects; it does not
pretend every stop in a partially overlapping trip occurred inside the hour. The M1
measurement week must repeat the strict share, scheduled coverage, and all three
classes using complete service-day windows before public coverage claims are accepted.
Evidence: `work/m0-evidence/strict-arrivals-20261115-60m.json` (**实测**).

1. **Observed stop-arrival delay (primary):** inferred actual arrival minus scheduled
   arrival for a route/direction/trip/stop event with accepted evidence. Publish median,
   p90, distribution, eligible count, observed count, and coverage. Never silently
   replace an unobserved event with an extrapolation.
2. **Observed headway (primary):** time between consecutive accepted arrivals for the
   same route, direction, and stop. For high-frequency service, report median/p90
   headway deviation, excess wait time, bunching, sample size, and coverage.
3. **First-stop departure delay (secondary):** retain for diagnostics and comparison,
   but suppress aggregate claims when coverage/sample thresholds fail.
4. **AT official punctuality (secondary benchmark):** preserve AT's first/final-stop
   definition for comparison; do not present it as the product's main network measure.
5. Every route/stop/time-period result must expose `observed / eligible`, percentage
   coverage, sample count, inference source, and confidence. Low coverage displays
   “insufficient observed data,” not a punctuality percentage.

The detailed decision is recorded in `adr/0003-primary-reliability-metrics.md`.

### 1.6 Static GTFS

| Item | Finding | Evidence |
|---|---|---|
| Download | `https://gtfs.at.govt.nz/gtfs.zip` | **实测**, HTTP 200 |
| Size | 24,659,311 bytes on 2026-11-10 | **实测** |
| Cache metadata | ETag and Last-Modified present | **实测** |
| Feed version | `VDV_Merge_119_2_C_4_338.08584079057965103722149836510CU53` | **实测** `feed_info.txt` |
| Validity | 2026-10-27 through 2027-02-07 | **实测** |
| Main rows including headers | routes 219; trips 32,950; stops 6,994; stop_times 987,374; shapes 532,631 | **实测** |
| Contractual update frequency | **未验证**; the official page exposes the current ZIP but no contractual cadence | **官方文档** review |

Use a weekly conditional request with ETag/Last-Modified and preserve the feed version
used for each service day.

### 1.7 AT punctuality and licence

AT defines a punctual service as one that uses the intended mode, leaves the first stop
no more than 00:59 early and 04:59 late, and reaches the final stop no more than 04:59
late. This is **官方文档** from AT's patronage, punctuality, and reliability page.

The September 2026 official workbook contains route-level monthly `Punctuality` and
`Reliability` sheets but no stop-by-time-of-day results. This is **实测**. Safe wording
is limited to that workbook; a claim that AT publishes no finer data anywhere remains
**未验证**.

AT states that its open data, including real-time and GTFS data, is available under
CC BY 4.0. Use: “Contains data sourced from Auckland Transport, licensed under CC BY
4.0” and “Not affiliated with Auckland Transport.” Evidence: **官方文档** at
<https://at.govt.nz/about-us/at-data-sources>,
<https://at.govt.nz/about-us/at-data-sources/general-transit-feed-specification/>, and
<https://dev-portal.at.govt.nz/api-terms-of-use>.

## 2. Databricks Free Edition

### 2.1 Official limits

| Requirement | Finding | Evidence |
|---|---|---|
| Compute | Serverless only; custom compute unsupported | **官方文档** |
| Fair-use quota | Numeric quota not published; compute can be disabled for the rest of the day and, in extreme cases, month | **官方文档** |
| Outbound internet | Restricted to trusted domains | **官方文档** |
| Custom storage | Custom workspace storage locations unsupported | **官方文档** |
| Jobs | Maximum 5 concurrent tasks/account | **官方文档** |
| Pipelines | One active pipeline per pipeline type | **官方文档** |
| SQL | One SQL warehouse, maximum 2X-Small | **官方文档** and **实测** |
| Account/governance | One workspace and metastore; no account console or account-level APIs | **官方文档** |
| Interactive login | Email OTP, Google, or Microsoft; no SSO/SCIM | **官方文档** |
| Reliability/use | No SLA/support policy; non-commercial use | **官方文档** |

Source: <https://docs.databricks.com/aws/en/getting-started/free-edition-limitations>.

### 2.2 Account tests

All temporary schemas, volumes, notebooks, and jobs were deleted after the tests.

| Test | Result | Evidence |
|---|---|---|
| PAT / SCIM `/Me` | Passed; the 30-day PAT authenticates REST calls | **实测** |
| SQL Statement Execution API | `SELECT 1` succeeded; warm latency 1.33-1.49 s, first stopped-warehouse call 6.75 s | **实测** |
| Files API to Volume | 34-byte fixture upload/download SHA-256 matched; final upload 1.09 s, download 1.12 s | **实测** |
| SQL reads Volume | `read_files` returned one row | **实测** |
| Auto Loader | `cloudFiles` + checkpoint + `availableNow=True` wrote/read one row | **实测** |
| Serverless Job | Success; 3 s setup and 38 s execution in final run | **实测** |
| Jobs cron validation | Paused 10 s, 5 s, and 1 s expressions were accepted by the API | **实测**; actual 1 s dispatch **未验证** |
| Jobs practical minimum | Official minimum is 10 seconds and scheduling may be delayed by minutes | **官方文档**; use 15 minutes here |
| Direct public S3 read | `s3://databricks-datasets/README.md` failed with `UNAUTHORIZED_ACCESS`, S3 HEAD HTTP 403 | **实测** |
| Storage credentials | API listed zero user storage credentials | **实测** |
| Private owner S3 | Not tested because it requires AWS IAM/storage resources | **未验证**; forbidden during M0 |
| Usage system table | `system.billing.usage` query succeeded but returned zero rows | **实测**; no numeric quota exposed |

The direct-S3 result is a negative feasibility test, not proof that every S3 pattern is
impossible. It is enough to reject direct S3 as the M1 default because the only relevant
private-bucket configuration path is unsupported/unproven and would require resources
that cannot be created before Checkpoint A.

### 2.3 Authentication decision

The PAT is approved only for M0 and owner-run local development and expires around
2026-12-12. It must never be copied to GitHub Actions.

Using the existing PAT through workspace APIs, the test created a temporary service
principal, generated a 600-second OAuth secret, and exchanged it at `/oidc/v1/token`.
Token issuance returned HTTP 200 (**实测**). `/Me` returned 403 because the temporary
principal had no workspace resource entitlement; this does not invalidate issuance.
The federation-policy endpoint returned HTTP 404 `ENDPOINT_NOT_FOUND`, consistent with
Free Edition lacking account-level federation APIs. Workload identity federation is
therefore unavailable in this workspace (**实测 + 官方文档**).

The secret and service principal were deleted, and `.env` was restored byte-for-byte.
No secret appears in evidence. OAuth M2M is the selected M1 CI/CD identity. M1 will
create a dedicated least-privilege principal, prove it can receive the required
workspace and Unity Catalog grants, and complete one Asset Bundle deployment. Its
secret may exist only in a GitHub `production` environment restricted to `main` and
requiring owner review, with a lifetime no longer than 90 days. The owner's PAT remains
forbidden in GitHub. Local Bundle deployment is the fallback only if Free Edition
cannot grant the service principal enough permission to deploy.

## 3. AWS cost model

### 3.1 Official pricing facts

- **实测**: the workspace hostname CNAMEs to `ohio.cloud.databricks.com`, then to an
  ELB name containing `us-east-2`; the Databricks workspace is in AWS `us-east-2`.
- **官方文档**: Lambda data entering/leaving the execution Region is charged at EC2
  data-transfer rates. Lambda lists free same-Region transfer only for named AWS
  services; a third-party Databricks public endpoint is not on that list:
  <https://aws.amazon.com/lambda/pricing/>.
- **官方文档**: AWS includes 100 GB/month of internet data transfer out, aggregated
  across services/regions except China and GovCloud:
  <https://aws.amazon.com/ec2/pricing/on-demand/> and
  <https://aws.amazon.com/s3/pricing/>.
- **官方文档**: accessing an AWS service in a different Region incurs inter-Region
  data-transfer charges based on source and destination; traffic crossing a Regional
  boundary typically incurs a charge:
  <https://aws.amazon.com/blogs/architecture/overview-of-data-transfer-costs-for-common-architectures/>.
- **官方文档**: Lambda includes 1M requests and 400,000 GB-s/month; list rates are
  US$0.20/M requests and about US$0.0000166667/GB-s:
  <https://aws.amazon.com/lambda/pricing/>.
- **官方文档**: EventBridge Scheduler includes 14M invocations/month; list rate is
  US$1/M: <https://aws.amazon.com/eventbridge/pricing/>.
- **官方文档**: S3 Standard is US$0.023/GB-month, PUT/LIST US$0.005/1,000, and GET
  US$0.0004/1,000 in the modeled region: <https://aws.amazon.com/s3/pricing/>.
- **官方文档**: CloudFront's current US$0 Free plan includes 100 GB transfer and 1M
  requests/month with no overage charge within the plan:
  <https://aws.amazon.com/cloudfront/pricing/>.
- **官方文档**: CloudWatch estimated-charge metrics update several times daily and are
  stored in us-east-1; alerts are delayed, not real-time:
  <https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/monitor_estimated_charges_with_cloudwatch.html>.

The `us-east-2` design avoids an explicit Regional boundary. It does not justify a
blanket “same Region is free” claim because the target is a third-party public endpoint;
the cost model uses standard internet DTO and the shared 100 GB internet allowance.
Moving the Lambda to another Region such as Sydney creates an explicit cross-Region
path to the Ohio endpoint. Official pricing treats that category separately from
internet DTO, so it must not be counted against the 100 GB internet-out allowance.
Sensitivity is `monthly_gzip_GB x published Sydney-to-Ohio inter-Region rate`; even
US$0.02/GB adds about US$0.48 at the p95-size 23.851 GB, while US$0.09/GB adds about
US$2.15 and breaks the US$1 budget. This is why collection and publication stay in
`us-east-2`. Free allowances and service tiers remain account-wide.

### 3.2 Measured workload input

The conservative size input comes from 223 successful protobuf responses in the
2026-11-12 14:24-18:09 NZDT window. Gzip p95 was **552,109 bytes** and maximum was
**561,820 bytes**. At 43,200 snapshots/month:

- p95-size generated data = **23.851 GB/month**; maximum-size sensitivity =
  **24.271 GB/month**;
- three-day storage = **2.385 GB-month** at p95 size and **2.427 GB-month** at maximum;
- same-Region Files API transfer remains below the shared 100 GB internet allowance;
- collector PUTs = 43,200/month;
- hourly publisher invocations/LISTs = 720/month;
- publisher S3 GETs = 43,200/month and merged Files API PUTs = 720/month.

That window's protobuf latency was 2.638 seconds mean, **4.442 seconds p95**, and 8.531
seconds maximum, with 223/226 successes (1.33% errors/timeouts). Use **2, 5, and 10
seconds** as the billed-duration sensitivity bands; 5 seconds is closest to the measured
p95 and 10 seconds is conservative. The recommended Lambda timeout remains **16
seconds** (`ceil(4.442 + 11)`). One bounded retry is allowed only when enough invocation
time remains. Timeout is not assumed to be billed duration. The local path is not a
substitute for an Ohio-based M1 measurement.

### 3.3 Monthly service detail: Files API push

Assumptions labelled **估算**: p95 compressed size with maximum-size sensitivity;
three-day raw retention; collector 128 MB with 2/5/10-second duration sensitivity;
merged publisher 128 MB for 30 seconds; 1 KB
log/invocation; website origin 0.1 GB, 10,000
S3 GETs, 1 GB viewer transfer, and 10,000 CloudFront requests.

| Service | Monthly calculation | Cost (US$) | Evidence |
|---|---|---:|---|
| Lambda | 43,200 collector + 720 publisher | 0.000 expected; 0.234-0.954 list-rate sensitivity | Full 400,000 GB-s / 1M-request allowance assumed available; see duration table |
| EventBridge Scheduler | 43,920 triggers | 0.044 | **估算**, list rate without free tier |
| S3 raw storage | 2.385 GB-month x 0.023 | 0.055 | **估算 from 实测 p95** |
| S3 raw PUT | 43,200 / 1,000 x 0.005 | 0.216 | **估算** |
| S3 raw GET | 43,200 / 1,000 x 0.0004 | 0.017 | **估算** |
| S3 raw LIST | 720 / 1,000 x 0.005 | 0.004 | **估算** |
| AWS internet out | 23.851 GB; maximum-size sensitivity 24.271 GB, within first 100 GB | 0.000 | **官方文档 + 估算 from 实测** |
| Website S3 | 0.1 GB + 10,000 GET | 0.006 | **估算** |
| CloudFront | 1 GB + 10,000 requests, within US$0 plan | 0.000 | **官方文档 + 估算** |
| CloudWatch Logs | 43,920 KB x 0.50/GB plus three-day retention | 0.022 | **估算**, before free tier |
| SSM Standard / IAM | Standard parameter and roles/policies | 0.000 | **官方文档** |
| SNS / one tag-filtered Budget / US$5 email alarm / stop Lambda | Normal month has no stop invocation; notification volume negligible/free-tier | 0.000 | **估算**; stop and email paths are separate |
| **Expected total** | With available Lambda allowance and normal free tiers | **about 0.40 incl. 10% contingency** | Accepted M0 estimate; validate in M1 measurement week |

The account model assumes the full Lambda always-free allowance is available. All three
duration cases remain far below 400,000 GB-s and 1M requests, so the accepted expected
estimate remains approximately **US$0.40/month including 10% contingency**. Maximum snapshot size changes storage
by less than US$0.001/month while the 100 GB transfer allowance remains available.

| Collector duration | Collector GB-s | Lambda GB-s incl. publisher | Lambda list rate incl. requests | Project list-rate total + 10% contingency |
|---:|---:|---:|---:|---:|
| 2 s | 10,800 | 13,500 | US$0.234 | about US$0.66 |
| 5 s | 27,000 | 29,700 | US$0.504 | about US$0.96 |
| 10 s | 54,000 | 56,700 | US$0.954 | about US$1.45 |

The 2-second case is optimistic, 5 seconds is close to the measured 4.442-second p95,
and 10 seconds is the conservative operating sensitivity. Timeout remains 16 seconds;
timeout is not the same as billed duration.

The budget fails if the Lambda allowance assumption changes or deployment creates a
charged cross-Region path. At US$0.09/GB, the p95-size workload would add about US$2.15.
M1 reconciles the tag-filtered bill with project-side byte/request/duration telemetry.

### 3.4 30-second cadence cost and decision

Using the same conservative 552,109-byte p95 and published free allowances:

| Item | 60 seconds | 30 seconds |
|---|---:|---:|
| Weekly AT calls | 10,080 | 20,160 |
| Monthly snapshots | 43,200 | 86,400 |
| Monthly gzip data | 23.851 GB | 47.702 GB |
| Three-day S3 storage | 2.385 GB-month | 4.770 GB-month |
| S3 PUT | US$0.216 | US$0.432 |
| S3 GET | US$0.017 | US$0.035 |
| Scheduler list-rate allowance | US$0.044 | US$0.087 |
| CloudWatch log estimate | US$0.022 | US$0.044 |
| Modeled subtotal | about **US$0.36** | about **US$0.71** |
| Expected project total | about **US$0.40** | about **US$0.79** incl. 10% contingency |

Both cadences fit AT's quota and the 100 GB internet-out allowance. The 30-second path
is below the US$1 nominal ceiling only while the shared Lambda/transfer/CloudFront free
allowances remain available, and it exceeds the project's **US$0.60 projected-month
operational stop gate**. Without Lambda's allowance it is materially above US$1.

**Decision: retain 60 seconds.** Doubling collection adds about US$0.40/month but is
estimated to add no more than 0.87 percentage point of unique stop-event capture in the
measured window. This is a poor budget/reliability trade. Reconsider only after M1 has
full-day AWS evidence and a project-manager-approved budget/metric change.

### 3.5 Publisher upload granularity

| Criterion | One Volume upload per snapshot | One merged upload per hour |
|---|---|---|
| Monthly Files API calls | 43,200 | 720 |
| Publisher Lambda work | About 60 sequential HTTP uploads/hour; preliminary 90 s allowance | One S3 batch read/merge plus one upload; materially shorter network time |
| Auto Loader input | 43,200 small files/month | 720 hourly files/month |
| Idempotency | Object key can map 1:1, but 60 retry states/hour | Deterministic hour key and manifest; replace only after full validation |
| Validation | Per-file hash is simple | Validate every member hash/size/status plus merged-file hash and snapshot count |
| Failure scope | One snapshot retry | One hourly batch retry; original S3 snapshots remain source of truth |

**Decision:** merge each completed UTC hour into one deterministic file before Files
API upload. Each record carries capture timestamp, HTTP status, original byte count,
and original SHA-256; the hourly manifest also carries snapshot count, ordered member
hashes, merged byte count, and merged SHA-256. Upload to a temporary name, verify, then
publish the deterministic final name. Repeating an hour with the same manifest is a
no-op; a conflicting manifest fails closed. This reduces Files API calls and Auto Loader
small files by 60x and removes roughly 59 network round trips per hour. It does not
change S3 raw-object cadence or retention.

### 3.6 Push versus direct S3

| Criterion | Lambda -> Files API -> Volume | Databricks direct S3 |
|---|---|---|
| Free Edition feasibility | **实测 passed** Files API and Auto Loader | Public S3 **实测 failed 403**; private credential path **未验证/unsupported** |
| Transfer | 23.851 GB/month at p95 size, US$0 within shared 100 GB | Similar/lower; exact path **未验证** |
| AWS runtime | Adds hourly publisher Lambda | No publisher Lambda |
| Complexity | Explicit retries, checksums, idempotent copy | IAM trust, storage credential/external location, region policy |
| Recommendation | **Use for M1** | Do not use unless a later isolated private-storage test succeeds |

If cost or duration invalidates the margin, degrade only in this order: shorten raw
retention, merge uploads more aggressively, publish only derived data, then return to
Checkpoint A. Direct S3 is not a fallback because the tested Free Edition path returned
403. Do not lower the 60-second cadence without a project-manager decision.

## 4. Two-layer automatic stop guardrail

This is **设计**, not an AWS change. It must be built and rehearsed before any M1
collector or publisher is enabled.

### Project cost boundary

Create exactly one US$1 monthly actual-cost AWS Budget filtered by the activated
user-defined cost allocation tag `Project=akl-bus-reliability`. Use this same project
budget for both automatic stop layers; do not create an additional project budget.

AWS does not expose a user-defined cost allocation tag in Billing until at least one
tagged resource exists. The owner must then activate `project`; appearance and
activation have billing-system delay. Production collection must remain disabled until
the tag is active and the project filter is selectable. Sources:
<https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/activating-tags.html> and
<https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html>.

Terraform applies `Project=akl-bus-reliability` and `ManagedBy=terraform` through
provider `default_tags` and explicit resource tags wherever supported. A tag-filtered
Budget can still miss charges
that AWS does not allocate to a resource tag, including some data-transfer lines. Cover
that gap by calculating a daily project-only shadow cost from captured bytes, Lambda
duration/invocations, S3 requests/storage, and publisher transfer. During the M1
measurement week, reconcile tagged Cost Explorer/Budget values with this shadow cost;
stop and report if tag coverage is incomplete or the projected month exceeds US$0.60.

### Layer 1: active shutdown

1. Configure 50%, 80%, and 100% notifications on the single tag-filtered project Budget.
2. Send the 100% Budget notification to the project stop SNS topic.
3. Subscribe an idempotent stop Lambda. Its role may only set the project collector and
   publisher reserved concurrency to `0`, disable project Scheduler schedules, write
   minimal logs, and publish the final owner notification.
4. The stop Lambda must never disable itself; repeated events must be harmless.

### Layer 2: deny-all

Attach one AWS Budgets Action to the same tag-filtered project Budget at the US$1 actual
threshold. It attaches a project-owned `Effect: Deny`, `Action: *`, `Resource: *` policy
only to the project collector and publisher execution roles. The Budgets action role can
attach only that named policy to those named roles. Recovery is manual.

### Account-wide detection

The `EstimatedCharges` metric is account-wide and cannot enforce a project-tag boundary.
Its alarm therefore uses a **US$5** threshold in `us-east-1` and sends email only through
an email-only SNS notification path with no stop-Lambda subscription. It must never
invoke or publish into the project stop path. Account-wide unexpected-spend detection
is owner-managed through AWS Cost Anomaly Detection; neither mechanism is treated as a
project-B automatic stop signal.

### Resource isolation

Every project-B resource name uses an `akl-bus-reliability-` prefix and the mandatory
project tag. Its Terraform backend/state key and locking resources are dedicated to
project B. Terraform must not import, modify, query as a dependency, or reuse another
project's buckets, queues, roles, schedules, topics, state, or naming prefixes.

### Migration / tag-budget controls incorporated

The six previously approved supplements are part of the M1 gate:

1. Leave the existing `NZ Migration Data Product` and its US$3 tag-filtered Budget
   untouched; project B never imports, modifies, depends on, or reuses its resources.
2. Use dedicated `akl-bus-reliability-` names, roles, topics, policies, Terraform
   backend/state key, and locking resources in `us-east-2`; Migration remains isolated
   in `ap-southeast-2`.
3. Apply `Project=akl-bus-reliability` and `ManagedBy=terraform` through Terraform
   `default_tags` plus explicit
   tags where supported. Production remains disabled until the owner activates the
   cost-allocation tag and it is selectable in Billing.
4. Create exactly one additional US$1 actual-cost Budget filtered by that tag. Together
   with Migration's existing US$3 Budget, this stays within the first two free Budgets;
   do not create a third Budget.
5. Use that one project Budget for the stop SNS notification and deny-all Budget Action.
   Keep the account-wide US$5 `EstimatedCharges` email path physically separate so it
   can never stop project B.
6. Maintain daily project shadow cost and reconcile it with tagged AWS billing. Enable
   account-wide Cost Anomaly Detection, and stop project B if tag coverage is incomplete
   or projected monthly cost exceeds US$0.60.

### Rehearsal and limitations

- Rehearse both layers on disposable test functions, roles, and schedules before M1.
  Verify zero concurrency, disabled schedules, attached deny policy, and recovery.
- Use synthetic SNS/Budget test events; do not wait to spend US$1.
- Billing data updates only several times daily. Neither layer can guarantee shutdown
  at exactly US$1, and an invocation already running can finish.
- Keep normal estimated spend near the current US$0.40 free-tier estimate, not near
  the threshold; the full-list-rate sensitivity is already above US$1.
- Create only one project Budget. The stop topic and email-only billing-alarm path must
  remain separate so the account-wide US$5 alarm cannot stop project B.

After Checkpoint A and guardrail rehearsal, M1's first week is the full-day/multi-day
measurement week. Record snapshot size, latency, error rate, and actual AWS cost daily.
If the projected monthly trend exceeds **US$0.60**, stop the collector/publisher and
report before continuing.

## 5. Checkpoint A

**Checkpoint A was approved on 2026-11-15.** The approved decision is the 60-second
Files-API-push architecture, revised primary metrics, approximately US$0.40 expected
monthly model, dual local/AWS target, and guarded M1 measurement week. M1 local
implementation is underway; no AWS resource or production collector exists.

Approval does not itself authorize production. Before collection starts, M1 must:

1. create and rehearse both automatic-stop layers before enabling the schedule;
2. activate and verify the project cost-allocation tag and tag-filtered US$1 Budget;
3. enable Cost Anomaly Detection and the separate account-wide US$5 email alarm;
4. prove least-privilege OAuth M2M Bundle deployment or use the documented local
   fallback; the owner's PAT never enters GitHub;
5. measure full-day/multi-day AWS cost, latency, errors, and coverage during the first
   guarded week, stopping at a projected US$0.60 month or incomplete tag coverage;
6. repeat strict observed coverage and the three missing-stop classes over complete
   service days during the M1 measurement week;
7. obtain explicit owner confirmation before creating the GitHub repository
   `auckland-bus-reliability`; AWS resource creation must follow the separate first-plan
   review gate.

No AWS resource has been created. The first `terraform apply` remains blocked on the
restricted identity and PM review package.
