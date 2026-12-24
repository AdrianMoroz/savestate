"""Match exact active and lockfile-only crate versions against OSV; fail closed on errors."""
import json
import subprocess
import sys
import tomllib
import urllib.request
from pathlib import Path
root = Path(__file__).resolve().parents[1] / "backend"
lock = tomllib.loads((root / "Cargo.lock").read_text())
packages = [p for p in lock["package"] if p.get("source","").startswith("registry+")]
# cargo tree excludes optional crates not selected by the current Linux build.
tree = subprocess.check_output(["cargo","tree","--locked","--edges","normal,build","--prefix","none","--format","{p}"],cwd=root,text=True)
active = set()
for line in tree.splitlines():
    words=line.split()
    if len(words)>=2 and words[1].startswith("v"):
        active.add((words[0],words[1][1:]))
queries = [{"package":{"ecosystem":"crates.io","name":p["name"]},"version":p["version"]} for p in packages]
req=urllib.request.Request("https://api.osv.dev/v1/querybatch",data=json.dumps({"queries":queries}).encode(),headers={"Content-Type":"application/json"})
with urllib.request.urlopen(req,timeout=30) as f:
    data=json.load(f)
if len(data["results"])!=len(packages):
    raise RuntimeError("Incomplete OSV response")
found=False
for p, r in zip(packages,data["results"]):
    if r.get("vulns"):
        selected=(p["name"],p["version"]) in active
        print("ACTIVE" if selected else "LOCKFILE ONLY",p["name"],p["version"],[v["id"] for v in r["vulns"]])
        found|=selected
print("Scanned",len(packages),"locked crate versions,",len(active),"selected package versions (including root).")
sys.exit(1 if found else 0)
