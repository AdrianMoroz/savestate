# Install a CI-built Game Preservation Observatory image

These instructions are for the archive produced by the manual **Container integration**
GitHub Actions workflow after its integration tests and high/critical image scans pass.
The bundle includes a native Linux image, a SHA-256 checksum, reviewed dataset,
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
docker compose pull db
docker compose up --no-build --pull never -d
docker compose ps
curl --fail http://127.0.0.1:8080/readyz
```

The checksum checks transfer integrity, not the identity of the artifact publisher.
Download artifacts only from the trusted repository and successful workflow run.
Keep the same project/volume on subsequent updates; the first install uses a fresh
volume under the explicit `preservation-observatory` project name. No old v0.4 database
is migrated automatically. Back up any existing instance before changing versions.

The generated .env contains three unique passwords, and is not included in the CI
artifact. Never paste passwords into issue trackers or public logs. The database is
private; the application is only reachable on server loopback. Preserve these boundaries.
Use the Nginx template in deploy/ as a starting point for HTTPS and per-IP limits; replace
domain and certificate paths, provision TLS, run nginx -t, and restrict firewall ports.
No cloud hostname or certificate is hardcoded. Do not publish 5432 or 8080.

## Upgrade without compiling on the server
Back up first using `sh scripts/backup.sh`. Verify and load the next trusted image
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
