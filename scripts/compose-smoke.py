"""Smoke-test a prestarted disposable stack, never a production server.
Run from project root, after docker compose up. No destructive data operations.
"""
import json
import os
import subprocess
import time
import urllib.request
from urllib.error import HTTPError, URLError
from http.client import RemoteDisconnected

base="http://127.0.0.1:"+os.environ.get("OBS_PORT","8080")
def get(path,method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request(base+path,method=method),timeout=10) as r:
            return r.status,r.headers,r.read()
    except HTTPError as r:
        return r.code,r.headers,r.read()
def ready(probe=get, sleep=time.sleep, attempts=90):
    for _ in range(attempts):
        try:
            s,h,b=probe("/readyz")
            if s==200 and json.loads(b)["mode"]=="postgresql": return
        except (URLError, OSError, RemoteDisconnected):
            # Docker may accept the connection while its app is still booting.
            pass
        sleep(2)
    raise RuntimeError("PostgreSQL application not ready")
def compose(*args):
    return subprocess.check_output(["docker","compose",*args],text=True)
def main():
    ready()
    status,headers,body=get("/api/v1/stats")
    assert status==200 and json.loads(body)["record_count"]==845
    checksum=json.loads(body)["publication_id"]
    assert checksum=="3b796661ddb28dab62426a64e9bd05044be1d7006c51b552c95f70ac9d7f7caa"
    assert get("/")[0]==200
    assert get("/api/v1/private-review-queue")[0]==404
    assert get("/pipeline/data/tracker.sqlite")[0]==404
    assert get("/api/v1/records","POST")[0]==405
    # Confirm same snapshot can be republished without duplicates.
    out=compose("run","--rm","--no-deps","publisher")
    assert any(json.loads(line).get("new_publication") is False for line in out.splitlines() if line.startswith("{")),out
    compose("restart","app")
    ready()
    assert json.loads(get("/api/v1/stats")[2])["publication_id"]==checksum
    # No secrets are printed. The SQL test is harmless even if incorrectly permitted (WHERE false).
    sql="UPDATE catalog_record SET title=title WHERE false"
    result=subprocess.run(["docker","compose","exec","-T","db","sh","-c",'PGPASSWORD="$APP_DB_PASSWORD" psql -h 127.0.0.1 -U observatory_reader -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c "$1"',"sh",sql],capture_output=True,text=True)
    assert result.returncode!=0 and "permission denied" in result.stderr,result.stderr
    print("PASS: Compose startup, public HTTP, protected paths, deterministic republish, restart and reader restrictions")

if __name__ == "__main__":
    main()
