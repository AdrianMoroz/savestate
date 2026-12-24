"""Reject private files in Git's index; print names, never file contents."""
import fnmatch
from pathlib import PurePosixPath
import subprocess
import sys

PRIVATE_NAMES = {
    ".netrc", ".npmrc", ".pypirc", "secrets.json", "credentials.json",
    "credentials.yml", "credentials.yaml", "compose.override.yml",
    "compose.override.yaml",
}
PRIVATE_DIRS = {".ssh", ".aws", ".oci", ".kube", ".terraform", "secrets", "backups"}
PRIVATE_PATTERNS = (
    "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "id_rsa*",
    "id_ed25519*", "id_ecdsa*", "*.tfstate", "*.tfstate.*", "*.tfvars",
    "*.tfvars.json", "*.sqlite", "*.sqlite3", "*.sqlite-wal", "*.sqlite-shm",
    "*.db", "*.db-wal", "*.db-shm", "*.dump", "*.dump.gz", "*.sql.gz",
    "*.bak", "*.tar", "*.tar.gz",
)

def forbidden(path):
    parts = PurePosixPath(path).parts
    name = parts[-1].lower()
    if name == ".env.example":
        return path != ".env.example"
    if name == ".env" or name.startswith(".env."):
        return True
    if name in PRIVATE_NAMES or any(p.lower() in PRIVATE_DIRS for p in parts[:-1]):
        return True
    if any(fnmatch.fnmatchcase(name, pattern) for pattern in PRIVATE_PATTERNS):
        return True
    return path.startswith(("pipeline/export/", "artifacts/")) or path == "deploy/nginx.conf"

def main():
    files = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    rejected = [p for p in files if p and forbidden(p)]
    # Only the three explicitly empty password assignments and a port may be committed.
    example = subprocess.check_output(["git", "show", ":.env.example"], text=True)
    permitted = {"POSTGRES_PASSWORD=", "APP_DB_PASSWORD=", "PUBLISHER_DB_PASSWORD=", "OBS_PORT=8080"}
    actual = [line.strip() for line in example.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if len(actual) != len(permitted) or set(actual) != permitted:
        rejected.append(".env.example (unexpected or nonempty assignment)")
    if rejected:
        for path in rejected:
            print("Forbidden tracked file:", repr(path))
        return 1
    print("Public-file policy passed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
