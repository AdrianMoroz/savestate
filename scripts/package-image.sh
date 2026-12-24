#!/bin/sh
set -eu
# Package both already-built, locally scanned images. Does not publish to any registry.
cd "$(dirname "$0")/.."
arch=$(docker image inspect preservation-observatory:0.5 --format '{{.Architecture}}')
case "$arch" in amd64|arm64) ;; *) echo "Unsupported image architecture" >&2; exit 1;; esac
dest="artifacts/observatory-v0.5-$arch"
mkdir -p "$dest"
trap 'rm -f "$dest/image.tar.tmp" "$dest/image.tar.gz.tmp"' EXIT
docker save preservation-observatory:0.5 preservation-observatory-postgres:17.12 -o "$dest/image.tar.tmp"
gzip -n -c "$dest/image.tar.tmp" > "$dest/image.tar.gz.tmp"
mv "$dest/image.tar.gz.tmp" "$dest/image.tar.gz"
rm "$dest/image.tar.tmp"
sed '/^[[:space:]]*build:/d' compose.yaml > "$dest/compose.yaml"
cp .env.example "$dest/"
mkdir -p "$dest/deploy" "$dest/scripts"
cp -R dataset "$dest/"
cp deploy/bootstrap-roles.sh deploy/nginx.conf.example deploy/observatory-proxy.inc "$dest/deploy/"
cp scripts/init-env.py scripts/backup.sh "$dest/scripts/"
cp LICENSE DATA-LICENSE.md "$dest/"
cp DEPLOYMENT.md "$dest/README.md"
cp -R artifacts/sbom "$dest/"
(cd "$dest" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
echo "Prepared $dest"
