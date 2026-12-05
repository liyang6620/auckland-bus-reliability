# ADR 0001: AWS collector and 60-second cadence

- Status: Accepted at Checkpoint A
- Date: 2026-11-15
- Scope: M0 feasibility decision only

## Context

The project must keep monthly AWS cost at or below US$1, must not use Azure, and must not run production collection in GitHub Actions. Databricks Free Edition remains the processing platform, but its outbound access and fair-use compute limits make it unsuitable as the continuous collector.

The owner's computer cannot remain on for unattended measurement. M0 has two limited
local windows but no morning-peak or full-day coverage. Local collection must be
foreground-only, supervised, and allowed to stop when the terminal or computer closes.

AT publishes a 35,000 calls/week quota. A 60-second aggregate-feed poll uses 10,080 calls/week, leaving headroom for retries and diagnostics. A 30-second poll would use 20,160 calls/week and leaves less room for retries.

The final supervised sample completed 120/120 requests. Per snapshot, supplied delays
covered 24.08% of planned stops and first-stop departure delay covered 13.50% of matched
trip updates. Counterfactual downsampling measured two-hour unique stop-event coverage
of 61.00% at 120 seconds and 61.87% at 60 seconds. Using the same 0.87-point marginal
gain as an upper bound gives at most 62.75% at 30 seconds. Same-trip interpolation found
zero missing planned stops bracketed by observed stops; missing stops were outside the
observed range and cannot be safely interpolated.

DNS resolves the Databricks workspace through `ohio.cloud.databricks.com` to an AWS
ELB in `us-east-2`. AWS documents free same-Region Lambda transfer only for named AWS
services; it does not grant that blanket exemption to a third-party public endpoint.
Cross-Region service access is a separate billed category and is not the 100 GB/month
internet data-transfer-out allowance.

## Decision

Use AWS Lambda outside a VPC, triggered by EventBridge Scheduler every 60 seconds. Call the AT aggregate Realtime endpoint once per invocation. Prefer protobuf, gzip the raw response, and write an immutable object to an hourly-partitioned S3 raw prefix. Keep the AT key in SSM Parameter Store Standard as a `SecureString` encrypted with the AWS-managed key, never in code, logs, screenshots, or browser assets. Run collector Lambda, publisher Lambda, raw S3, and the website bucket in `us-east-2`; place only the required `EstimatedCharges` billing alarm in `us-east-1`.

Do not change to 30 seconds for M1. At conservative p95 size it doubles monthly data
from 23.851 GB to 47.702 GB and raises expected project cost from about US$0.40 to about
US$0.79 including contingency. Although this remains under the nominal US$1 ceiling
with shared free allowances, it exceeds the US$0.60 operational trend gate for an
estimated unique-event gain no larger than 0.87 percentage point.

Default raw retention is 3 days pending the measured cost. Set Lambda reserved concurrency to 1 and fail closed on missing/denied secret or S3 permissions. Use an explicit product User-Agent and bounded retries. The collector timeout is 16 seconds, derived from the afternoon/early-evening protobuf p95 of 4.442 seconds plus 11 seconds for cross-Pacific variation, gzip/S3 work, and logging. Model billed duration separately at 2/5/10 seconds; do not treat the timeout as execution duration.

The processing path is hourly S3-to-Databricks Files API push. The publisher merges a completed UTC hour into one deterministic file and uploads it with one Files API call, rather than uploading 60 snapshots separately. Every member retains capture timestamp, HTTP status, byte count, and SHA-256; an hourly manifest adds member count, ordered hashes, merged byte count, and merged SHA-256. Temporary-name upload, verification, and deterministic final naming make retries idempotent. This reduces monthly Files API calls and Auto Loader input files from 43,200 to 720.

M0 proved Files API upload/download and Auto Loader `availableNow` from a Volume. A direct public S3 read from serverless Spark failed with HTTP 403, and Free Edition does not support custom workspace storage locations, so direct owner-bucket access is not an accepted fallback.

Use an S3 website bucket plus CloudFront HTTPS for compact gold exports. Do not use a custom domain, Route 53, WAF, or other non-whitelisted service.

## Cost gate

The afternoon/early-evening window has 223 successful protobuf responses. Gzip size
p95 is 552,109 bytes and maximum is 561,820 bytes. P95 size at 43,200 invocations/month
is 23.851 GB generated and 2.385 GB-month with three-day retention; maximum-size
sensitivity is 24.271 GB and 2.427 GB-month. This is deliberately conservative but is
not a full-day distribution.

- S3 PUTs are about US$0.216/month at the public US$0.005/1,000 rate.
- The expected model assumes the full Lambda always-free allowance; M1 verifies actual usage and cost daily.
- 3-day S3 raw retention is about `US$0.0970 x C_MB` per month.
- Same-Region Databricks public-endpoint traffic is budgeted conservatively as standard EC2 internet data transfer out and uses the shared 100 GB allowance; it is not described as an unconditionally free Lambda-to-AWS-service path.
- A publisher in another Region, such as Sydney, creates an explicit cross-Region path to Ohio and must use the published inter-Region rate rather than the 100 GB internet allowance. At 23.851 GB/month, every US$0.01/GB adds about US$0.24; US$0.09/GB adds about US$2.15 and fails the budget.
- CloudFront's current US$0 plan includes 100 GB and 1M requests/month; keep the site within that plan.

The expected model assumes the full Lambda 400,000 GB-s and 1M-request always-free
allowance and remains approximately US$0.40/month including 10% contingency. Preserve list-rate sensitivity for
2/5/10-second collector duration: approximately US$0.66, US$0.96, and US$1.45/month
respectively after 10% contingency. All three duration cases remain within the Lambda
allowance; the table tests the consequence if that allowance is unavailable.

After Checkpoint A and guardrail rehearsal, the first M1 week measures complete-day
size, latency, error-rate, and actual-cost distributions in AWS. Record these daily and
stop/report if the projected monthly trend exceeds US$0.60.

If the gate fails, degrade in this order: shorten retention, merge uploads more aggressively, publish only derived data, then return to Checkpoint A. Do not fall back to the tested 403 direct-S3 path and do not silently exceed B1.

## Budget Action guardrail

Create exactly one US$1 monthly actual-cost Budget filtered by the activated cost
allocation tag `Project=akl-bus-reliability`. The primary layer sends its 100% notification
to the project stop SNS topic; an idempotent stop Lambda sets only project collector and
publisher concurrency to zero and disables only project Scheduler schedules. The second
layer is a Budgets Action on the same project Budget that attaches a project-owned
`Effect: Deny, Action: "*", Resource: "*"` policy only to those execution roles.

The first tagged resource must exist before the owner can activate the `project` tag in
Billing, and billing activation is delayed. Production remains disabled until the tag
is active and selectable as the Budget filter. Tag all supported resources through
Terraform default and explicit tags. Because some charges, including data transfer, may
not carry the tag, maintain a project-only shadow cost from bytes, duration, requests,
and storage. Reconcile it daily during the M1 measurement week and stop/report at a
US$0.60 projected monthly trend or incomplete tag coverage.

The account-wide CloudWatch `EstimatedCharges` alarm is not a stop input. Set it to US$5
in `us-east-1` and route it only to an email notification path with no stop-Lambda
subscription. Account-wide anomalies are handled through owner-managed Cost Anomaly
Detection.

This is not a real-time hard stop: AWS cost data updates only several times daily and a
current invocation can finish. M1 must rehearse both project layers with synthetic events
and disposable project-prefixed resources before production.

All names use the `akl-bus-reliability-` prefix and all supported resources carry the
mandatory project tag. Project B owns a separate Terraform backend/state key and locking
resources and must not import, modify, depend on, or reuse another project's resources,
state, roles, names, or notification paths.

## Consequences

Positive:

- 60-second polling fits the published AT quota with retry headroom.
- AWS runtime is limited to the explicit whitelist.
- The collector is independent of Databricks outbound restrictions.
- The architecture is Terraform-redeployable in the owner's personal AWS account.
- Full-day measurement occurs on the intended AWS path rather than relying on an owner
  computer remaining awake.

Risks:

- The measured compressed response size or cross-Region deployment could make AWS-to-Databricks transfer exceed US$1.
- Hourly merge correctness and publisher duration still require an implementation test.
- Budget Actions are delayed and cannot guarantee an exact US$1 ceiling.
- A tag-filtered Budget can omit untagged/unsupported cost lines; project telemetry and
  the US$0.60 trend gate are required compensating controls.
- M0 lacks morning-peak/full-day coverage; M1's guarded measurement week must close
  that evidence gap.
- The 24.08% planned-stop and 13.50% first-stop coverage figures prohibit presenting a
  network punctuality rate without visible coverage and sample-size qualifiers.

