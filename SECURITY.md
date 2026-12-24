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
  resources, private DB, separate random credentials. The DB must be writable and its
  default image initialization privileges are retained.
- Automated dependency and image scan configuration. npm and Rust lockfiles pinned;
  upstream container tags and GitHub action major-version tags should be digest/SHA
  pinned in a production release following provenance review. CI scans still pending.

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
