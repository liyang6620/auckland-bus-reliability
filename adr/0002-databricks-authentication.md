# ADR 0002: Databricks automation authentication

- Status: Draft for Checkpoint A
- Date: 2026-11-13
- Scope: M0 feasibility decision only

## Context

The owner supplied a 30-day personal access token for M0 and local development. It
expires around 2026-12-12. M0 proved that the token works with SCIM `/Me`, Files API,
SQL Statement Execution API, Unity Catalog, and Jobs API. It must not become a
production or GitHub Actions credential.

Databricks recommends OAuth for unattended workloads. Workload identity federation is
unavailable in this Free Edition workspace, while OAuth M2M token issuance for a
workspace service principal was measured successfully.

The workspace API test created a temporary service principal and a 600-second OAuth
secret. OAuth M2M token exchange returned HTTP 200. The token's SCIM `/Me` request
returned 403 because the new principal had no resource entitlement; token issuance
itself is proven. The federation-policy API returned HTTP 404 `ENDPOINT_NOT_FOUND`,
consistent with the official Free Edition limitation that account-level APIs are not
available. The test deleted the secret and principal and restored `.env` byte-for-byte.

## Decision

Use the PAT only for M0 and owner-run local development. Store it only in ignored
`.env` or the owner's local Databricks profile, never in the repository, screenshots,
logs, or CI output. Revoke it when M0/local setup is complete or by its expiry date.

Use OAuth M2M as the selected Asset Bundles CI/CD identity. In M1, create one dedicated
service principal and grant only the project workspace-folder, job, SQL/serverless, and
Unity Catalog catalog/schema/Volume/table permissions required by the Bundle. Before
enabling deployment, prove that Free Edition can grant those permissions and that the
principal completes one `databricks bundle deploy` and validation run.

Store the client secret only in a GitHub `production` environment. That environment
must require owner review and allow deployment only from `main`. The secret lifetime
must not exceed 90 days and rotation follows `docs/databricks-oauth-runbook.md`. The
client ID may be an environment variable; neither secret nor token may appear in logs,
artifacts, repository files, screenshots, or unprotected repository secrets.

If Free Edition cannot grant the necessary permissions or the deployment proof fails,
CI remains test/offline-validation only and the owner performs Bundle deployment
locally. Workload identity federation can be reconsidered after an edition change. The
owner's PAT is never an allowed GitHub credential.

## Consequences

- M0 retains the temporary PAT only for local tests; it does not enter GitHub.
- M1 explicitly tests least-privilege service-principal grants and one real Bundle
  deployment before CI/CD is considered proven.
- GitHub deployment is approval-gated, `main`-only, and uses a maximum-90-day secret.
- Local deployment remains a documented fallback, not the default while M2M works.
- Secret rotation and emergency revocation are operational responsibilities documented
  in the runbook.
