# First Terraform apply review — PM gate

Prepared: 2026-11-16 (Pacific/Auckland)

Status: **STATE BOOTSTRAP APPLIED AND VERIFIED. A fresh real main-stack plan is ready
for the second PM gate; the main stack has not been applied.**

The owner enabled both account-level billing settings and the case-sensitive `Project`
cost-allocation tag is active. AWS CLI 2.40.2 uses `aws login` short-term credentials;
Terraform runs only after an in-memory STS assumption of the restricted deployer role.
No access key was created.

## Plan summary

The state bootstrap and main stack each used fresh authenticated Terraform 1.16.6 plans
under the restricted assumed role. The main plan was generated after the delay,
website, and guardrail remediation.

| Stack | Add | Change | Destroy | Important state |
|---|---:|---:|---:|---|
| State bootstrap (real, applied) | 5 | 0 | 0 | One Project-B S3 state bucket plus public-access block, AES-256 encryption, TLS-only policy, and local random suffix |
| Main M1 stack (real, not applied) | 46 | 0 | 0 | Collector and publisher schedules are `DISABLED` |

The approved bootstrap plan was applied as 5 added / 0 changed / 0 destroyed. No
import, destroy, Migration resource query, or Migration state read was run.

## Resource, region, and tag inventory

All regional workload resources use the `us-east-2` provider. The only `us-east-1`
resources are the separate email-only billing path. IAM, Budgets, and CloudFront are
global services. There is no `ap-southeast-2` provider, alias, data source, import, or
remote-state dependency.

| Placement | Planned resources |
|---|---|
| `us-east-2` state bootstrap | 1 S3 bucket, public-access block, AES-256 configuration, TLS-only bucket policy; 1 local `random_id` |
| `us-east-2` workload | 2 private S3 buckets and 8 supporting configurations/policies/object; 3 Lambda functions; 3 three-day log groups; 1 Lambda permission; 2 disabled Scheduler schedules and 1 group; 1 stop SNS topic, 1 topic policy, and 2 subscriptions; 4 SSM Standard parameters |
| `us-east-1` billing-only | 1 email-only SNS topic and subscription; 1 `EstimatedCharges` alarm at US$5; no connection to the shutdown Lambda |
| Global | 5 IAM roles, 5 inline role policies, 1 deny-all managed policy; 1 US$1 tag-filtered Budget and 1 automatic Budget Action; 1 CloudFront distribution and 1 origin access control |

The 46-resource type totals are: 1 Budget, 1 Budget Action, 2 CloudFront resources,
3 log groups, 1 billing alarm, 11 IAM resources, 3 Lambdas, 1 Lambda permission,
10 S3 resources, 3 Scheduler resources, 6 SNS resources, and 4 SSM parameters.

Both AWS providers apply default tags:

- `Project=akl-bus-reliability`
- `ManagedBy=terraform`

Every resource type that supports AWS tags receives them. Untaggable attachment and
policy resources inherit isolation through their Project-B-named parent. Every
nameable project resource uses the `akl-bus-reliability-` prefix (log groups and SSM
parameters use the equivalent namespaced path).

The case-sensitive `Project` cost-allocation tag was activated and visibly verified as
`Active` before the real bootstrap plan and apply.

## Bootstrap apply result

The saved real plan applied successfully: **5 added / 0 changed / 0 destroyed**.
Targeted post-apply checks against only the new Project-B state bucket confirmed:

- region `us-east-2`;
- `Project=akl-bus-reliability` and `ManagedBy=terraform`;
- all four S3 public-access-block controls enabled;
- server-side encryption `AES256`;
- a deny policy for insecure transport.

## Estimated monthly cost

Accepted M0 estimate: **about US$0.40/month including 10% contingency**, assuming the
account's Lambda always-free allowance remains available.

| Service | Expected monthly cost |
|---|---:|
| Lambda | US$0.000 expected within allowance |
| EventBridge Scheduler | US$0.044 |
| S3 raw storage | US$0.055 |
| S3 raw PUT | US$0.216 |
| S3 raw GET/LIST | US$0.021 |
| Internet data out to Databricks Files API | US$0.000 within shared 100 GB allowance |
| Website S3 | US$0.006 |
| CloudFront | US$0.000 within free plan assumptions |
| CloudWatch Logs | US$0.022 |
| SSM, IAM, SNS, one additional Budget, billing alarm, normal stop path | US$0.000 expected |
| **Total with contingency** | **about US$0.40** |

The hard stop remains US$1. Production stays disabled if the project cost-allocation
tag is not active/selectable, if tag coverage is incomplete, or if the projected month
exceeds US$0.60. Billing data is delayed, so the two shutdown layers cannot guarantee
stopping at exactly US$1.

## Identity statement

Type only: **AWS Management Console plus AWS CLI `aws login`, console-only IAM
bootstrap user with computer passkey MFA, then assumed restricted IAM role.** No access
key exists. Root is signed out and is not used for Project B planning or deployment.

The CLI login and role assumption were verified without exposing credentials. AWS's
`SignInLocalDevelopmentAccess` managed policy is attached to the bootstrap user solely
to mint short-lived CLI credentials with that user's existing permissions.

## Cost Anomaly Detection prerequisite

The AWS-managed account-wide all-services monitor already exists. A Project-B-named
US$0.01 daily email subscription also exists, and the console lists its recipient. This
direct Cost Anomaly Detection email subscription has no confirmation-state or resend
control and does not issue a setup confirmation email; it sends only when a qualifying
anomaly is detected.

## Local acceptance evidence

- Unit tests: 27 passed; shared-core line coverage remains above the 80% CI floor.
- Ruff, Python compilation, core cloud-import boundary, sensitive-literal scan,
  Compose validation, Terraform formatting/validation, main mock plan, and bootstrap
  mock plan: passed.
- Normalized local and AWS-contract replay SHA-256 values are identical; replay match
  is `true` after the gold schema/name changes.
- A new supervised 30-minute real-AT run completed collector -> bronze -> silver ->
  gold -> local website with 31/31 HTTP 200 snapshots and no request errors. It
  produced 8,514 silver events: 3,163 elapsed/high-confidence primary events and 5,351
  sequence-confirmed diagnostics excluded from primary metrics. Primary delay p10,
  median, and p90 were -303, -17, and 181 seconds.
- Sequence audit: 39.73% of sequence-confirmed last-seen timestamps were still future
  predictions, which confirms why those records cannot enter primary metrics.
- Static GTFS: all 8,514 events matched; 8,420 matched scheduled epoch exactly and the
  maximum difference was one second. GTFS 24:00+, service date, and Auckland timezone
  tests pass.
- Corrected website screenshots:
  [`docs/evidence/m1-local-real-data-corrected.png`](evidence/m1-local-real-data-corrected.png)
  and [`docs/evidence/m1-local-insufficient-masked.png`](evidence/m1-local-insufficient-masked.png).
- The site displays route short names and stop names. All 7,206 insufficient groups
  mask delay/headway values; zero masking or unknown-name failures were found.
- Work plus tmp remains below the 1 GiB limit. Docker images were not rebuilt because
  they were already available. Docker's data VHDX may remain on C until free space
  falls below 30 GiB.

## Alarm count and Migration impact

The main plan adds **one** CloudWatch metric alarm, the separate email-only account
billing signal in `us-east-1`. The stop path remains the Project-tag-filtered Budget,
SNS, shutdown Lambda, and Budget Action; the account alarm cannot invoke shutdown.

The restricted deployer role and bootstrap user both deny account-wide
`cloudwatch:DescribeAlarms`. In addition, Project B is prohibited from reading other
regions or Migration resources. The requested all-account total `<= 10` is therefore
**not verified**; it must be confirmed without granting Migration access or guessed
from incomplete regional data.

Migration impact is none: the plan contains no `ap-southeast-2` provider/literal, no
Migration name, import, data source, backend key, or remote-state reference. Every
planned name and mutable resource remains Project-B-prefixed/tagged.

## Next PM decision required

The state bootstrap gate is complete and the fresh real restricted-role main plan is
ready. Resolve or explicitly accept the alarm-count caveat, then obtain the PM's second
explicit approval before apply. Production schedules must stay disabled until both
shutdown layers are created and rehearsed and the guarded measurement run is approved.
