# v0.5 verification — 23 December 2026

| Check | Result |
| --- | --- |
| Rust build/tests, pinned Rust 1.100.1 | 19 passed |
| PostgreSQL 17.12 integration (restricted logins) | 1 passed |
| Python pipeline/preview | 27 passed |
| Frontend production build | Passed (Node 24.24.0 local) |
| Frontend source-level security assertions | 12 passed |
| Chromium browser tests, demo mode | 10/10 desktop + mobile total |
| Chromium browser tests, PostgreSQL mode | 10/10 desktop + mobile total |
| Native Rust container readiness probe | Passed against PostgreSQL service |
| Actual Docker Compose v5.8.1 configuration validation | Passed (source and deployment-only manifests) |
| npm audit | No reported vulnerabilities |
| Visual checks | Desktop 1440×950 and mobile 390×844 screenshots inspected |
| Docker daemon | Blocked: Unix socket creation not permitted |
| Image build, Trivy image scans, GitHub Actions, ARM64 | Configured, not executed |
| Live HTTPS/Nginx, external DAST and production load test | Pending |

The dataset and publication checksum remain unchanged:
3b796661ddb28dab62426a64e9bd05044be1d7006c51b552c95f70ac9d7f7caa
(845 records, 7 documented profiles, 10 observations).

Fresh npm ci followed by production build passed. npm audit checked 122 dependencies.
OSV checked 224 locked Rust registry crate versions; 170 selected package versions
including the root. No selected crates were flagged. The same two optional lockfile
packages remain advisory matches (libsqlite3-sys and rsa); see v0.4 test results.
Git dry-run confirmed that local SQLite, review queue, compiled frontend, credentials
and test output are ignored for publication to Git.
