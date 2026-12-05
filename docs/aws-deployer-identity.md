# Project-B restricted AWS deployer design

Status: complete for console and short-lived CLI access. The console-only bootstrap
user, passkey MFA, restricted deployer role, attached policy, and permissions boundary
are in place. Console and CLI role assumption were verified. No access key exists.

## Identity type

Use the IAM role named `akl-bus-reliability-deployer`. Root was used only to bootstrap
the chain and complete account-level prerequisites and has been signed out. Project B planning and deployment use the
console-only `akl-bus-reliability-bootstrap` IAM user, computer passkey MFA, and a role
switch into the deployer. The bootstrap user has no access keys.

The role trust policy permits the account's IAM principals only when MFA is present.
The bootstrap user has a project-named assume-only policy, AWS's password-change
support needed for first sign-in, and AWS's `SignInLocalDevelopmentAccess` policy
required for `aws login`. The latter only mints short-lived credentials with the
user's existing permissions. It intentionally has no permissions boundary: the
earlier proposed assume-only boundary would also have blocked the mandatory initial
password change and MFA enrollment. The deployer role itself has the restricted
`akl-bus-reliability-boundary` policy both attached and set as its permissions boundary.
Repository files never contain account IDs or ARNs copied from the console.

The boundary was amended after a denied Cost Explorer test to include the required
Cost Anomaly Detection and read-only Cost Explorer actions. The owner subsequently
enabled IAM access to Billing information as an account-level prerequisite.

During the approved main-stack apply on 2026-11-17, Terraform refresh proved that
`logs:DescribeLogGroups` and `ssm:DescribeParameters` require `Resource="*"` even when
all created resources are Project-B scoped. Those two read-only metadata actions were
added without adding any write authority. CloudFront OAC creation also cannot carry
request tags, so it has a create-only exception; OAC reads and the initial uppercase
`Project` tag are separately allowed. Distribution creation still requires
`aws:RequestTag/Project=akl-bus-reliability`, and subsequent mutation remains guarded
by `aws:ResourceTag/Project=akl-bus-reliability`.

## Deny-first controls

Attach a permissions boundary and a session policy with these non-negotiable denies:

1. Deny region-aware actions when `aws:RequestedRegion` is neither `us-east-1` nor
   `us-east-2`. Global IAM, Cost Explorer, Budgets, CloudFront, STS identity checks, and
   tagging APIs are the only explicit global exceptions.
2. Deny every service outside the approved whitelist: Lambda, EventBridge Scheduler,
   S3, CloudFront, SSM Standard parameters, CloudWatch Logs, the one CloudWatch billing
   alarm, SNS, IAM, Budgets/Budget Action, Cost Explorer read-only, STS, and tagging.
3. Deny resource creation unless the API supports both the
   `Project=akl-bus-reliability` request tag and a name beginning
   `akl-bus-reliability-`.
4. Deny mutation of a resource whose `Project` tag is absent or different. For services
   that do not support tag conditions, enumerate only Project-B resource patterns.
5. Deny IAM user/access-key creation and all policy/role mutation except Project-B
   roles, policies, instance profiles, and service-linked-role operations that are
   demonstrably required. Role passing is limited to Project-B Lambda and Budgets roles.
6. Deny changes to the deployer role, its trust policy, and its permissions boundary.
7. Deny S3 access except explicitly supplied Project-B bucket names and the dedicated
   Project-B Terraform state/lock resources. Never grant list/read against all buckets.

The regional deny makes `ap-southeast-2` unusable. Terraform configuration must also
contain no provider alias, data source, remote-state reference, import, or backend key
that enumerates or depends on Migration resources.

## us-east-1 exception

Only the account-level `EstimatedCharges` alarm and its email-only notification path
belong in `us-east-1`. The role must not create collector, publisher, data, website, or
automatic-stop resources there. Those are all `us-east-2`.

## Verification before apply

- Record only the type: “AWS Console/AWS CLI `aws login`, assumed IAM role.”
- Use IAM policy simulation with Project-B and non-Project-B sample names.
- Prove an allowed read-only call in `us-east-2`.
- Prove denial for a harmless read-only call targeted at another region, without
  enumerating that region's resources.
- Prove denial for one non-whitelisted service.
- Prove denial for an IAM name without the Project-B prefix.
- Keep simulation output free of identifiers and credentials.

## CLI authentication selected for Terraform

Owner operating preference (2026-11-29): all AWS login pages must open in the Codex
in-app browser. The owner enters passwords and MFA codes there. Do not open an external
browser or a visible PowerShell login window, and do not ask the owner to transfer an
authorization code through chat. Reuse the existing browser session. For CLI access,
return to the existing bootstrap IAM-user session in the in-app browser, authorize
`aws login --remote` there, then assume the Project B restricted role in memory. The
active switched-role session returned an AWS 400 error for this authorization; selecting
the bootstrap IAM-user session succeeded. CloudShell environment creation remains denied
to the restricted role.

Do not create an AWS access key. The preferred local flow is AWS CLI `aws login`, which
exchanges the existing interactive console authentication for short-lived CLI
credentials, followed by an STS assume-role into `akl-bus-reliability-deployer` with
MFA present. Terraform must run only while those short-lived assumed-role credentials
are active. Never write the returned credentials, account identifier, role ARN, or login
URL into repository files, chat, screenshots, or command transcripts.

AWS CLI 2.40.2 was installed on 2026-11-16. `aws login` now supplies short-lived
bootstrap-user credentials, followed by an in-memory STS assumption of the restricted
deployer role. CloudShell environment creation was denied by the restricted role and
is not the selected route. Keep output free of identifiers and do not access any other
Region or Migration resource/state. Access keys remain prohibited.

The owner completed the account-level billing prerequisites, and the case-sensitive
`Project` cost-allocation tag was activated and verified. A real restricted-role
bootstrap plan was 5 add / 0 change / 0 destroy and applied successfully on 2026-11-16.

