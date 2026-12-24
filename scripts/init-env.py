"""Create a new local .env without overwriting existing credentials."""
import os
import secrets
from pathlib import Path
p = Path(__file__).resolve().parents[1] / ".env"
fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
with os.fdopen(fd, "w") as f:
    for key in ("POSTGRES_PASSWORD", "APP_DB_PASSWORD", "PUBLISHER_DB_PASSWORD"):
        f.write(f"{key}={secrets.token_hex(32)}\n")
    f.write("OBS_PORT=8080\n")
print("Created .env with separate random credentials. Keep it private.")
