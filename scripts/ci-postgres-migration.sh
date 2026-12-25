#!/bin/sh
set -eu
# Disposable GitHub-hosted CI only. No changes to any production database.
test "${GITHUB_ACTIONS:-}" = true
: "${RUNNER_TEMP:?missing CI runner temporary directory}"
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d "$RUNNER_TEMP/savestate-pg17.XXXXXX")
old_image='postgres:17.12-alpine3.25@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325'
old() {
  OBS_DB_IMAGE="$old_image" docker compose --project-directory "$PWD" --env-file "$PWD/.env" \
    -p savestate-pg17-rehearsal -f "$work/compose17.yaml" "$@"
}
cleanup() {
  old down -v || true
  rm -rf "$work"
}
# The old project uses its own distinct isolated network and fresh named volume.
sed -e 's@pgdata_v19_alpine:/var/lib/postgresql@pgdata_v17_rehearsal:/var/lib/postgresql/data@' \
    -e 's@^  pgdata_v19_alpine:@  pgdata_v17_rehearsal:@' compose.yaml > "$work/compose17.yaml"
trap cleanup EXIT
old config --quiet
docker pull "$old_image"
old up --no-build --pull never -d publisher
old wait publisher
query="SELECT a.publication_id || ':' || count(r.record_id) || ':' || extract(epoch from p.published_at)::text FROM catalog_active a JOIN catalog_publication p USING (publication_id) JOIN catalog_record r USING (publication_id) GROUP BY a.publication_id,p.published_at"
old_state=$(old exec -T db psql -U observatory_admin -d observatory -At -v ON_ERROR_STOP=1 -c "$query")
case "$old_state" in 3b796661ddb28dab62426a64e9bd05044be1d7006c51b552c95f70ac9d7f7caa:845:*) ;; *) echo "Unexpected source catalogue" >&2; exit 1;; esac
old exec -T db pg_dump -U observatory_admin -d observatory -Fc > "$work/source.dump"
test -s "$work/source.dump"
# Restore into the new project's empty cluster with bootstrap roles initialized.
docker compose up --no-build --pull never -d --wait db
docker compose exec -T db pg_restore -U observatory_admin -d observatory --exit-on-error --single-transaction < "$work/source.dump"
new_state=$(docker compose exec -T db psql -U observatory_admin -d observatory -At -v ON_ERROR_STOP=1 -c "$query")
test "$old_state" = "$new_state"
echo 'PASS: PostgreSQL 17 to 19 logical restore preserved active publication, record count and publication timestamp'
# Normal integration tests start the app and confirm idempotent publishing and reader restrictions.
