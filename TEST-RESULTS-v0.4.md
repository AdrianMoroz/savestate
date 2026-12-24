# v0.4 test results — 22 December 2026

| Check | Result |
| --- | --- |
| Rust API and catalogue tests | 19 passed |
| PostgreSQL integration test | 1 passed |
| Python ingestion and preview regression tests | 27 passed |
| React link validation and SSR escaping | 11 URL cases + 1 escaping assertion passed |
| Frontend build | Passed |
| Source revision approval gate | Passed in disposable copy (held revision 970 until approved) |
| Role bootstrap with PostgreSQL 17.12 | Passed with actual psql and SCRAM/password logins |
| Live HTTP with restricted reader | 845 records served |
| Backup/restore | 845 rows restored and reader DELETE denied |
| Bundled snapshot validation | Revision 969, 845 records; original checksum retained |
| Compose and CI YAML syntax | Parsed |
| Docker Compose, image scan, nginx, GitHub Actions | Not run locally |
| Full browser XSS/CSP/DAST or load tests | Not run |

Dependency scan: npm audit reported zero vulnerabilities in 119 dependencies.
OSV checked 224 locked Rust registry crate versions, with 170 selected package versions
(including the project root). No selected packages were flagged. Two unused lockfile
packages were flagged: libsqlite3-sys 0.30.1 (RUSTSEC-2026-0459) and rsa 0.9.10
(RUSTSEC-2023-0071/GHSA-c38w-74pg-36hr). Verify again when updating features,
targets or dependencies. This is not a guarantee of absence of vulnerabilities.

Original publication SHA-256:
3b796661ddb28dab62426a64e9bd05044be1d7006c51b552c95f70ac9d7f7caa
