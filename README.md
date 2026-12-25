# SaveState — The Game Preservation Tracker

Open-source PC game preservation catalogue with a Python ingestion and review pipeline,
Rust/Axum API, PostgreSQL and React/TypeScript. The included snapshot (source revision
969) contains 845 provisional PC-related records, ten reviewed documentary observations,
four reviewed base-game identities and no independent playability tests.

## Quick local demo (no PostgreSQL required)

Rust 1.100.1 or later. The compiled frontend is bundled.

```sh
cd backend
cargo run --locked -- serve --demo
```

Open http://127.0.0.1:8080. The demo exposes a read-only public catalogue from bundled JSON.
To rebuild frontend: Node 26.15.1 (see `frontend/.node-version`) and `cd frontend && npm ci && npm run build`.

## Start the restricted PostgreSQL deployment

Install Docker Engine/Desktop and Compose v2. From project root:

```sh
python scripts/init-env.py
docker compose config --quiet
docker compose up --build -d
docker compose logs -f app
```

The first command generates three distinct random hex passwords (admin, publisher and
reader) into a private .env. It refuses to overwrite an existing .env. Keep it private.
Do not publish database ports, commit credentials or paste them into issue trackers.
Compose stores runtime credentials in service environments; administrators with Docker
access can see them. For a managed production environment, migrate to a secret manager.

The PostgreSQL 19 Alpine stack uses a NEW named volume `pgdata_v19_alpine` rather than reusing PostgreSQL 17 or earlier data directories. It will seed the bundled snapshot on a fresh install. PostgreSQL 17 installations must follow the logical backup/restore procedure in [DEPLOYMENT.md](DEPLOYMENT.md#upgrade-postgresql-17-to-19) before starting the app; the old volume is not automatically attached. If you have existing custom
publications, back them up before upgrading and plan an explicit restore/migration.
Existing volumes are not deleted or migrated automatically. Never use `docker compose down -v` against valuable data.

Initialization creates dedicated logins, then a short-lived migrator runs schema changes.
The publisher can insert immutable catalogue versions and update the active pointer,
but cannot modify historical records, create tables or delete data. The Rust service
can only SELECT, verifies it is using the reader role and closes its database connection
after loading the immutable active snapshot. It needs a restart after a successful publication.

The public service is bound to host loopback only. PostgreSQL uses a private network
and has no public port. The Compose app containers run as a non-root user, drop Linux
capabilities, use read-only filesystems, and have bounded RAM, CPU and process counts.
The DB starts directly as the unprivileged PostgreSQL user (UID/GID 70), drops all
capabilities, and retains a writable data volume. Its patched Alpine image removes
the unused privilege-switching executable from the runtime filesystem.
The default memory limits are initial estimates; build and run on a sufficiently sized
machine and measure. Image build itself may need considerably more memory.

## Update data

See `pipeline/README-v0.2.md` for the established ingestion commands. Python must run
outside the public runtime: the data and review queue are not copied into the runtime image.

```sh
cd pipeline
python tracker.py ingest --contact "your project contact"
python enrich.py stage
python enrich.py match --contact "your project contact" --count 100
cd ..
python scripts/stage-export.py
```

After a new upstream revision, the stage script generates a detailed local
`pipeline/export/revision-review.json` diff and refuses to replace the public dataset
until an explicit `--approve-revision REVISION` is supplied. Inspect actual source changes,
links, evidence and row mappings; the command is an approval mechanism, not a truth
verification system. The older evidence seed is tied to revision 969 and must not be
automatically attached to changed source rows. Manual review remains essential.
No scheduled refresh or automatic evidence promotion is enabled.

Then, after approval:

```sh
cd backend
cargo run --locked -- validate
cd ..
docker compose run --rm publisher
docker compose restart app
```

Publication is transactional and repeated publication of identical data is idempotent.
A failed import or publication should not change the active database pointer. The
staging export filesystem itself is not a transaction; don't run two exports concurrently.

## Security and deployment

Read [SECURITY.md](SECURITY.md) for threat model, test results and outstanding work.
The application uses a static musl Scratch image with auditable Rust dependency
metadata, and CI generates separate application, PostgreSQL and frontend CycloneDX
SBOMs plus Rust toolchain provenance. These inventories supplement, not replace,
source dependency audits and runtime tests.
The API has process-wide token-bucket limits (120-request burst, 60/s sustained;
download burst 8, 2/s sustained), 24 concurrent request-handler slots, request URI
and query bounds, body rejection, handler timeouts and a pre-serialized catalogue
download. Limits are initial defaults, not measured production capacity. The handler
semaphore is not a limit on the complete network response lifetime.

Use the supplied `deploy/nginx.conf.example` and `deploy/observatory-proxy.inc`
as a starting point for a host nginx reverse proxy. Substitute your actual domain and
certificate paths, obtain a valid certificate, verify config with `nginx -t`, and keep
the application port private. The proxy uses direct peer IPs for per-client quotas
and limits connections. If using a CDN or another load balancer, configure trusted
real-IP ranges rather than accepting arbitrary forwarded headers. Restrict firewall
to required public ports (80/443) and administrative SSH access. Do not expose port 8080
or PostgreSQL. HSTS is sent only at the HTTPS proxy. No reverse proxy or domain has been
deployed by this release. The supplied config is a template, not locally tested nginx.

### Backup / recovery

```sh
sh scripts/backup.sh
```

This saves a restricted-permission custom-format database dump in ignored local
`backups/`. Back up the staging DB, source snapshots, evidence review files, and
credentials separately and encrypt/store copies outside the server. Schedule backups
with retention only after verifying disk capacity. Rotate credentials separately.
Restore first to a **disposable cluster** with bootstrap roles initialized; use
`pg_restore --exit-on-error`, verify the active publication checksum and counts,
then validate read-only privileges before opting into a real recovery. Do not restore
over the active database without a deliberate migration/recovery plan.

## Test

```sh
cd backend
cargo test --locked
# Optional: use a DISPOSABLE cluster; test creates login roles
TEST_DATABASE_URL=postgresql://admin:password@localhost/test cargo test --locked --test postgres -- --ignored
cd ../pipeline
python -m unittest -v
cd ../frontend
npm ci
npm run build
node --experimental-strip-types security-test.mjs
npm audit
cd ..
python scripts/audit-rust.py
```

GitHub Actions configurations include normal tests, exact-version dependency checks,
a runtime container scan, and disposable Docker Compose smoke test. They have not
yet run on GitHub in this release. The local Docker daemon was blocked; real Chromium tests passed against both demo and PostgreSQL modes.

## Data and licenses

Application code MIT; combined source-adapted data CC BY-SA 4.0; Wikidata CC0.
See DATA-LICENSE.md, manifest and source history. The 845 records are not a census of
unique PC releases, and historical source classifications are not verified current
playability. Source-supplied links are external; do not treat them as trusted downloads.

## v0.5 — Container integration and GitHub-ready release

v0.5 preserves the reviewed snapshot and v0.4 security controls. Rust and Node
toolchain versions, dependency lockfiles, multi-architecture base image manifests
and GitHub action commits are pinned. The runtime has no new apt-get package install;
a small Rust loopback healthcheck replaces curl inside the image. This improves
build repeatability but does not assert bit-for-bit reproducible image output.

Actual Chromium browser tests are in frontend/tests/ and cover desktop and mobile
search, filters, evidence details, downloads, hostile API payloads, CSP and responsive
layout. Start demo or production app, then:

```sh
cd frontend
npm ci
npx playwright install chromium
npm run test:e2e
```

Set OBS_BASE_URL for a different address, or CHROMIUM_EXECUTABLE for an existing
compatible local Chromium binary. GitHub Actions uses Playwright's own browser.
The local verification used Node 24 and Debian Chromium 156; CI now uses pinned Node 26.15.1, matching the Docker build stage.

### GitHub
Create an empty repository when ready, then initialize and push the source:

```sh
git init -b main
git add .
git status --short
git commit -m "Initial Game Preservation Observatory v0.5"
git remote add origin https://github.com/YOUR-ACCOUNT/YOUR-REPOSITORY.git
git push -u origin main
```

Review all staged paths before pushing. Generated frontend dist, dependency directories,
review queues, staging database, .env, local backups and test reports are excluded.
The source snapshot and curated dataset are intended for public reuse with attribution.
The downloadable development archive retains the local staging database for convenience;
do not bypass .gitignore for that database or the review queue. A clean checkout needs
a frontend build for local UI; to reconstruct staging from scratch, import the source
snapshot and review identities/evidence again before exporting any replacement dataset.

The CI workflow runs unit/integration tests. Security scans dependencies. Container
integration builds the pinned Docker image, starts a disposable Compose stack, tests
it, runs real Chromium on desktop and mobile, and scans both application and database
images. A manual run can optionally produce an architecture-specific deployment bundle
(amd64 or arm64) with a checksum; no registry write or server deployment is automatic.
See [DEPLOYMENT.md](DEPLOYMENT.md). All CI workflows are prepared, not yet remotely run.

The explicit Compose project name `preservation-observatory` stabilizes volume names
in new v0.5 deployments. It will not automatically attach an existing v0.4 project
volume; migrate deliberately if needed.
