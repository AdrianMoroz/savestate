# Security notes — v0.4

## Threat model and changes
- Public HTTP clients are untrusted; routes are read-only and use fixed in-memory
  queries. SQLx and SQLite use bound parameters; no publicly supplied shell commands.
- Source table strings and links are untrusted. React renders strings as text and
  validates absolute HTTP(S) links. Offline preview uses a hash-based CSP and
  validated link setters. External websites are still untrusted.
- Public export schema has explicit allowlists for records, profiles, nested
  observations, variants, identifiers, identity and manifests. String/list/file size
  bounds are enforced and source provenance URLs are pinned to the original source.
  Imported public JSON is treated as reviewed input, not a way to upload arbitrary secrets.
- Ingestion permits the two configured HTTPS API endpoints and refuses cross-origin
  redirects. Revision changes are held for explicit local review. Checksums prove
  consistency, not authenticity or factual accuracy.
- Admin/migrator, publisher and reader have separate logins; read and write group roles
  have explicit grants, checked on application startup. SQLx migrations run only
  with the admin. Historical rows are immutable to the publisher. No public admin
  UI or write endpoint is provided.
- Request size, time and rate limits plus cached download; proxy template per-IP
  rate/concurrent connection limits. No untrusted X-Forwarded-For is used for limits.
  No query strings in Rust trace spans; proxy access logs off in template.
- Docker read-only non-root application containers, dropped capabilities, limited
  resources, private DB, separate random credentials. The database uses a writable
  data volume and the hardened candidate runs without root privileges.
- Automated dependency and image scan configuration. npm and Rust lockfiles pinned;
  upstream base images and GitHub Actions are digest/SHA pinned. CI must pass on
  the exact release candidate.

## Verified locally (22 December 2026)
- Rust API tests exercise SQL/XSS-like input, URL and schema rejection, request limits,
  unsafe write rejection, public downloads, and security headers.
- PostgreSQL 17.12 integration test created separate logins, published twice with
  identical checksum, read the catalogue, rejected excess privileges and rejected
  unauthorized writes, deletes, truncation and table creation.
- Actual bootstrap shell script executed with psql, password-protected SCRAM logins,
  migration and publication, and live HTTP loaded all 845 rows with the reader.
- Actual pg_dump/pg_restore recreated 845 rows and restrictive grants in a disposable
  database. Docker wrapper, retention, offsite encryption and live recovery not tested.
- Python ingestion/preview regression tests, frontend build and source-level URL and
  React SSR escaping tests. Full browser execution and DAST are pending.
- npm and Rust vulnerability scans, subject to advisory database coverage; current
  exact results are listed in TEST-RESULTS.md.
- Compose and CI YAML parsed, but no Docker Engine, live Nginx or GitHub Actions
  available here. Do not claim production certification or full penetration testing.

## Remaining work before public launch
1. Run container image scanner and disposable Compose smoke test; address findings.
2. Run full browser tests, including stored XSS, CSP, and malicious URL attempts.
3. Deploy staging with a real domain/TLS, verify reverse proxy rules and firewall,
   and run a scoped OWASP ZAP baseline/DAST against that staging service.
4. Load-test against target hardware and tune quotas, DB memory and worker capacity.
5. Set up encrypted offsite backups/retention and verify restore regularly.
6. Establish maintainer review, source trust policy and an issue-reporting contact.
   Do not disclose secrets or exploit details in public issues; use a private report
   channel once the open-source repository is published.

## v0.5 addendum (23 December 2026)
Real Chromium tests now pass against both demo and PostgreSQL-backed service. Hostile
title/notes/link checks use browser route interception to simulate a compromised API
response; no independent exploit of the ingestion boundary is claimed. Inline script
insertion is blocked by actual browser-enforced CSP. Base images and action commits
are pinned; dependency audits run locally and image scan/Compose tests are configured
in CI. A local Docker daemon was blocked by the environment's Unix socket restriction,
so Docker image scanning, full Compose lifecycle and ARM64 build are outstanding.
The Nginx/HTTPS and external DAST tests remain outstanding.

## Public repository hardening

- Keep personal email addresses out of commit metadata by using the GitHub
  account's verified noreply address. Changing email preferences does not remove
  earlier commits. Coordinate a history rewrite separately if needed.
- Never commit actual credentials, private keys, local deployment overrides,
  Terraform state, database files, or backups. `scripts/check-public-files.py`
  validates the Git index, including empty password fields in `.env.example`.
  Gitleaks runs in CI with comments, summaries and report uploads disabled.
  Treat detected credentials as compromised: revoke/rotate them before cleanup.
- Dependabot checks Rust, npm, Docker, Docker Compose and GitHub Actions weekly.
  Review updates rather than automatically merging them.
- Enable GitHub native push protection, secret scanning and private vulnerability
  reporting in repository settings, and protect the main branch with required
  checks. These settings are separate from the version-controlled workflows.
  If private vulnerability reporting is enabled, use the repository's Security
  tab to report confidentially; do not post exploit details in public issues.
- Container readiness polling tolerates transient startup connection resets.
  CI logs only fixed startup stage markers and container state/exit/OOM counts
  to assist diagnosis without dumping environment values or arbitrary logs.
  Image scans are attempted independently of smoke-test success once images build.
  A failed smoke test or scan still prevents publishing a deployment artifact.
  A clean end-to-end CI run and staging deployment are required before launch.


## Runtime hardening and SBOM coverage (candidate)

The Scratch runtime contains the compiled static PIE executable, frontend, CA bundle
and build provenance. cargo-auditable embeds Rust crate inventory in the executable;
CI requires Trivy's CycloneDX inventory to contain expected Cargo components. npm
produces a separate production-dependency inventory from its lockfile. Existing
OSV and npm audits remain enabled. The exact bundled musl/CRT files are recorded by
hash and Rust toolchain version; these records do not constitute a complete native
library inventory or automatic musl vulnerability assessment. A passing scan is not
proof that every component is free of vulnerabilities.

The Alpine database image upgrades installed packages through signed Alpine
repositories and starts as UID/GID 70 with no Linux capabilities. The upstream
gosu executable is removed from the merged filesystem; it may still be present in
its original immutable layer. A fresh named data volume avoids silent ownership
or locale changes. Existing database installations require an explicit backup and
logical restore. Both images are scanned and packaged together, so deployment
does not pull a different untested database image. Package updates are resolved at
build time; the SBOM and image IDs describe each actual CI build.
