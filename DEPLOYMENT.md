# Install a CI-built Game Preservation Observatory image

These instructions are for the archive produced by the manual **Container integration**
GitHub Actions workflow after its integration tests and high/critical image scans pass.
The bundle includes both native Linux images, CycloneDX SBOMs and provenance, SHA-256 checksums, reviewed dataset,
Compose manifest without build instructions, role bootstrap, backup script and proxy
template. No actual image bundle has been built in the local development environment.

## Choose architecture
Run `uname -m` on your intended server. Choose amd64 for x86_64 or arm64 for aarch64.
On GitHub Actions, manually run Container integration, select that architecture and
enable package. Download its result after the workflow succeeds. A private repository
may consume your included Actions allowance; set a budget if applicable.

## Install on your server
Install Docker Engine and the Compose plugin, and extract the workflow artifact into
a private application directory. In that directory:

```sh
sha256sum --check SHA256SUMS
docker load -i image.tar.gz
python3 scripts/init-env.py
docker compose up --no-build --pull never -d
docker compose ps
curl --fail http://127.0.0.1:8080/readyz
```

The checksum checks transfer integrity, not the identity of the artifact publisher.
Download artifacts only from the trusted repository and successful workflow run.
Keep the same project/volume on subsequent updates; the first install uses a fresh
volume under the explicit `preservation-observatory` project name. The PostgreSQL 19 Alpine configuration uses the new `pgdata_v19_alpine` volume mounted at `/var/lib/postgresql`; its cluster lives in `19/docker`. The old PostgreSQL 17 `pgdata_v05_alpine` and older Debian volumes are not migrated automatically. If this is an upgrade, stop and follow the migration procedure below before starting the app. A new volume otherwise seeds only the bundled snapshot, not custom historical publications.

The generated .env contains three unique passwords, and is not included in the CI
artifact. Never paste passwords into issue trackers or public logs. The database is
private; the application is only reachable on server loopback. Preserve these boundaries.
Use the Nginx template in deploy/ as a starting point for HTTPS and per-IP limits; replace
domain and certificate paths, provision TLS, run nginx -t, and restrict firewall ports.
No cloud hostname or certificate is hardcoded. Do not publish 5432 or 8080.

## Upgrade without compiling on the server
Back up first using `sh scripts/backup.sh`. Verify and load both next trusted images
and update Compose/configuration according to the new release instructions. Do not
overwrite the existing .env or remove database volumes. Confirm data migration and
readiness in a staging environment before deploying. If rollback is required, restore
the previous image and compatible data backup; schema migrations may prevent a simple
image-only rollback.

## Verification and sizing
The default runtime memory ceilings are 384 MiB each for app and PostgreSQL. These
are prototype settings, not measured production resource requirements. Allow OS,
Docker, disk and proxy overhead; build images on CI rather than a tiny VM. Measure
resource use under actual traffic before opening to the public. Configure encrypted
offsite backups, monitoring and retention. The complete Compose/Trivy path must pass
on a supported Docker host before relying on this artifact in production.

## Upgrade PostgreSQL 17 to 19

Do not mount the PostgreSQL 17 data directory in PostgreSQL 19. Keep the existing
deployment directory, image, `.env` and database volume as a rollback option.
Rehearse the following on an isolated staging host first. Do not publish either
database port or delete old volumes.

1. With the **old** PostgreSQL 17 Compose configuration still active, stop the app
   and any ingestion/publisher processes, ensure there are no other database writers,
   and run `sh scripts/backup.sh`. Record the publication ID and record count before
   stopping the app. Verify that the dump exists, is nonempty, and copy it to
   encrypted offsite storage. Keep the credentials private.
2. Stop the old stack with `docker compose down` (never use `-v`). Verify and load the
   PostgreSQL 19 deployment bundle; retain the old configuration separately. Copy
   the existing private `.env` to the new deployment directory with restricted permissions.
   Start only the **new** database:
   `docker compose up --no-build --pull never -d --wait db`. Confirm that
   `docker compose exec -T db postgres --version` reports 19.0 and that the new
   volume is `pgdata_v19_alpine`. The bootstrap initializes the original role names.
3. Restore your verified PostgreSQL 17 custom-format dump into the fresh, empty
   database (replace the placeholder with your actual backup path):

   ```sh
   docker compose exec -T db pg_restore -U observatory_admin -d observatory \
     --exit-on-error --single-transaction < /path/to/verified-backup.dump
   ```

   Do not add `--clean`, ignore restore errors, or restore over another live database.
   If a restore fails, leave the original volume untouched; investigate and use a
   fresh isolated target for the next rehearsal.
4. Run `docker compose up --no-build --pull never -d`, check the application
   readiness, publication history, active publication ID and record count, and
   verify that only the administrator can migrate and the reader cannot write.
   The normal startup publisher can promote the bundled snapshot; for a custom
   active publication, supply the matching approved dataset or deliberately
   reconcile the active pointer before serving traffic. Do not assume that a
   matching row count alone proves a correct migration.
5. Rollback: stop the new stack without removing volumes; use the retained
   PostgreSQL 17 configuration, image, private `.env` and untouched old volume.
   Changes made after cutover do not automatically carry back to PostgreSQL 17.

The disposable CI migration rehearsal exercises an application-created
PostgreSQL 17 catalogue, logical dump/restore into PostgreSQL 19, and subsequent
normal smoke and authorization checks. This is not a substitute for rehearsing
your own backup, data, locale, extensions and downtime requirements.
