# Databricks OAuth M2M runbook

Status: M1 procedure; no persistent service principal or GitHub secret is created in M0.

## Bootstrap and least privilege

1. Create one service principal dedicated to this project. Do not reuse the repository
   owner's user identity or PAT.
2. Grant workspace access and only the dedicated Bundle workspace-folder and project
   job permissions required for deployment and execution.
3. Grant `USE CATALOG` and `USE SCHEMA` only on the project catalog/schema, plus the
   minimum `READ VOLUME`, `WRITE VOLUME`, table create/modify/select, and SQL/serverless
   permissions actually exercised by the Bundle. Record the final grant list after the
   M1 proof; do not grant workspace-admin or metastore-admin.
4. Generate an OAuth secret with a lifetime no longer than 90 days. Do not write it to
   a command transcript, evidence file, repository file, or general GitHub secret.
5. Put `DATABRICKS_CLIENT_SECRET` only in the GitHub `production` environment. Put the
   non-secret host and client ID in environment variables. Require the repository owner
   as reviewer and restrict deployment branches to `main`.
6. From an approved `main` workflow, run Bundle validation, deploy once, and execute a
   minimal validation job. If a required grant is missing, add only that grant and
   repeat. If Free Edition cannot supply it, remove the CI secret and use local deploy.

## Rotation

1. Start rotation before day 75; never allow the active secret to exceed 90 days.
2. Create a second overlapping secret for the same service principal.
3. Replace `DATABRICKS_CLIENT_SECRET` in the protected `production` environment. Never
   print or download the value through workflow artifacts.
4. Run the approval-gated `main` validation/deploy workflow and confirm the principal,
   Bundle target, and minimal validation job all succeed.
5. Delete the old secret immediately after validation. Record only creation, validation,
   deletion timestamps and secret IDs/fingerprints, never secret values.
6. If validation fails, restore the previous environment secret while it is still valid,
   diagnose permissions/authentication, and do not delete the old secret until recovery.

## Emergency revocation

Delete the active OAuth secret, disable or remove the GitHub `production` environment
secret, cancel active deployment runs, and inspect Databricks audit/job history. Create
a replacement only after the cause is understood. Revoke the owner's temporary PAT
separately when local M0/M1 bootstrap no longer needs it.
