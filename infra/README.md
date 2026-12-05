# Project B infrastructure gate

This directory is local implementation only. It has not been applied. Do not run
`terraform apply` until the PM has reviewed the first plan summary, regions, tags,
monthly estimate, restricted identity, local screenshot, and replay result.

## Region and isolation contract

- Workload resources: `us-east-2` only.
- Account-wide `EstimatedCharges` alarm and its email-only SNS topic: `us-east-1` only.
- Every taggable resource inherits `Project=akl-bus-reliability` and
  `ManagedBy=terraform`.
- No provider, data source, import, or remote state may target another project or region.
- Production Scheduler schedules default to `DISABLED`.

## State bootstrap

The state bucket is a separate, one-time bootstrap configuration under `bootstrap/`.
It uses an S3 lockfile, AES-256 encryption, TLS-only access, and a Project-B-only name.
It must itself be planned and reviewed before apply. Copy `backend.hcl.example` to an
ignored `backend.hcl` only after the bucket exists.

## Secrets

Terraform creates three SSM Standard SecureString placeholders, deliberately with no
real values in Terraform configuration or state. After an approved apply, seed their
values with `scripts/seed_aws_parameters.ps1`; the script accepts secure strings and
does not print them. Never put values into tfvars, plans, shell history, logs, or chat.

## Required sequence

1. Switch to the restricted `akl-bus-reliability-deployer` assumed role.
2. Plan/review the state bootstrap; apply only after explicit approval.
3. Confirm the case-sensitive `Project` cost-allocation tag is active before bootstrap;
   keep production disabled until it is selectable in Budgets/Cost Explorer.
4. Initialize the main stack with the dedicated backend.
5. Keep production schedules disabled; generate and redact the first plan summary.
6. Stop for PM approval before apply.
7. Apply guardrails and rehearse both layers before any collection schedule is enabled.
