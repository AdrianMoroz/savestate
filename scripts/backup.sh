#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
mkdir -p backups
file="backups/observatory-$(date -u +%Y%m%dT%H%M%SZ).dump"
# Do not leave a partial dump as if it were successful.
trap 'rm -f "$file.tmp"' EXIT
docker compose exec -T db pg_dump -U observatory_admin -d observatory -Fc > "$file.tmp"
test -s "$file.tmp"
mv "$file.tmp" "$file"
echo "Backup: $file"
