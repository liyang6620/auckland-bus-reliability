# Public portfolio release: local review

Status: **Stage A prepared locally; Stage B awaits separate PM and owner approval.**
No GitHub repository was created, no branch was pushed, and no website change was made.

## History audit

The audit covered 85 existing commits and 1,587 unique historical blob/path
appearances. Gitleaks 8.30.1 scanned all refs with its default rules and found
0 findings. The repository's `scripts/check_sensitive_literals.py` passed.
An additional exact-value comparison used local ignored configuration and
previous local plan artifacts in memory; no matched value was printed or added
to this report. The AWS CLI session had expired, so no new AWS login was
requested. The owner-maintained local account reference was compared, but
it was **not** independently refreshed by STS in this audit.

| Category | Historical matches | Treatment |
|---|---:|---|
| AWS access-key shape; account-bearing ARN; CloudFront distribution host; personal email; Windows user path | 0 each | No action |
| Locally recorded AWS account reference | 0 | Recheck with STS only if an existing short-term session is available before Stage B |
| Project B S3 bucket names, including the ignored backend bucket value | 0 | Keep ignored local plan and backend files private |
| AT API key; Databricks token; owner notification email | 0 each | Keep ignored local files private |
| Owner Databricks workspace host from ignored local configuration | 0 | Keep ignored local files private |
| Exact Project B IAM user name / role names | 5 / 25 | Fixed project-scoped operational names, not credentials; use an orphan public snapshot to omit their historical evolution |
| Private configuration: email, host, bucket and backend key values | 0 each | Keep ignored files private |
| Private configuration: three boolean settings and one AWS Region setting | Expected generic matches | Public generic settings, not secrets or account identifiers |

The exact Databricks workspace ID and service-principal ID were not available
in the local private files checked. No Databricks workspace-host pattern or
UUID-shaped value was found in historical text. This is a **verification
limit**, not proof that those two exact values were compared. PM should
resolve it before authorising Stage B if exact-value assurance is required.

The two Databricks host references raised during precheck are a public
documentation host and a regional service DNS name. Neither equals the owner
workspace host in ignored local configuration, so no file replacement was
needed. The 119 distinct 12-digit runs were classified by their containing
token and context: 35 occur inside hexadecimal hashes or hashed filenames;
84 are digits after decimal points in published delay/headway metrics. None
matched the locally recorded AWS account reference. They were not timestamps
or trip IDs. These counts are **distinct strings**, not appearance counts.

Images are outside text-secret scanners. A manual contact-sheet review of
the six early M1/M2 evidence screenshots found report pages rather than
console identity screens. The M3 images are site and design screenshots.
The README uses a cropped public website screenshot.

## History and public branch

**Selected:** a single-commit orphan branch `public-main` from the cleaned
working tree. The local `main` branch retains the complete original history.
The choice is conservative because exact operational IAM names appear in
historical documents and scripts, even though no credential or account-bound
identifier was found. Current Terraform and deployment source still contain
project-scoped role naming needed to explain the implementation; they contain
no account ID, bucket name or credential. No history was rewritten.

The root `.gitignore` covers `.env*`, `*.tfvars`, `backend.hcl`,
`*.tfstate`, `work/` and root `data/`. The owner-approved `.env.example`
exception contains an empty API key and generic local settings. The intentional
public files under `site/data/` remain tracked. The indexed tree contains no
private configuration or runtime data paths. Vendor font OFL and Leaflet BSD
2-Clause license files remain.

## Portfolio content and CI

The English README leads with the live report and a home-page image, states
three bus findings with denominators, explains the pipeline and limitations,
and links to the detailed [architecture](architecture.md). It says the final
gold was computed locally after Databricks returned `FEATURE_DISABLED`.
The original operational detail now lives in that architecture document;
Chinese work records remain in place. The project code has an MIT license
with a 2026 Yang Li copyright. A locally rendered
[README preview](evidence/public-readme-preview.png) is available for PM review;
the diagram is Mermaid and will render natively on GitHub.

The CI workflow uses `pull_request`, not `pull_request_target`, and grants
only `contents: read`. It references no Actions secret, AWS credential or
OIDC role. Fork pull requests therefore run the offline checks with a
read-only repository token. No GitHub secret or credential setup is planned.

Local gates: 67 pytest cases passed with 93.54% core coverage; Ruff, core
boundary, sensitive-literal scan, Terraform tag contract, replay hash,
Docker Compose configuration, Terraform formatting and validation passed.

### Planned public snapshot size

This is the staged file inventory before the single orphan commit; it excludes
ignored local data and private configuration. Total: **793 files,
33,001,120 bytes** (about 31.5 MiB).

| Directory | Files | Bytes |
|---|---:|---:|
| Repository root | 8 | 11,673 |
| `.github/` | 1 | 2,214 |
| `adr/` | 4 | 20,519 |
| `collector/` | 1 | 3,588 |
| `docker/` | 3 | 1,092 |
| `docs/` | 115 | 21,031,055 |
| `guardrail/` | 1 | 1,798 |
| `infra/` | 17 | 30,214 |
| `pipelines/` | 10 | 56,545 |
| `publisher/` | 1 | 15,740 |
| `resources/` | 1 | 2,009 |
| `scripts/` | 36 | 172,768 |
| `site/` | 563 | 11,555,266 |
| `src/` | 16 | 42,656 |
| `tests/` | 16 | 53,983 |

## Stage B boundary

PM and owner must both explicitly approve Stage B. Until then, do not create
a public repository, push a branch, update the website footer, or run a
CloudFront invalidation.

## Stage B completion (2026-12-05)

PM and owner approved Stage B. The reviewed snapshot was published as the
repository's `main` branch; the complete local history remains on
`private-history`. The remote has one branch, zero tags and no shared commits
with the private history. The default branch has six commits, matching local
`main`. GitHub renders the README and Mermaid diagram, and the final CI run
passed both jobs. No Actions secret, AWS credential or OIDC role was added.

The site footer now links to the public project repository. The existing
homepage was backed up before upload, and the only HTML difference was this
link. Only `index.html` was uploaded; no object was deleted. The `/index.html`
and `/` invalidation completed. The live homepage returned HTTP 200, sent
gzip for an HTML GET, showed the project link and retained the 59.1% bus
punctuality figure. Both viewport checks observed no 4xx/5xx responses.

Live footer screenshots: [1280 px](evidence/public-footer-live-desktop.png)
and [375 px](evidence/public-footer-live-mobile.png).
