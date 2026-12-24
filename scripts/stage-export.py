"""Regenerate isolated public JSON only after source revision/diff review."""
from pathlib import Path
import argparse
from collections import Counter
import json
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--approve-revision", type=int, help="Explicitly approve changed source revision after inspecting diff")
args=parser.parse_args()
with tempfile.TemporaryDirectory() as work:
    subprocess.run([sys.executable, str(root / "pipeline/enrich.py"), "export", "--out", work], check=True)
    old=json.loads((root / "dataset/manifest.json").read_text())
    new=json.loads((Path(work)/"manifest.json").read_text())
    old_rev=old["generated_from"]["revision"]; new_rev=new["generated_from"]["revision"]
    if new_rev!=old_rev:
        subprocess.run([sys.executable,str(root/"pipeline/tracker.py"),"changes"],check=True)
        old_records=json.loads((root/"dataset/records.json").read_text())["records"]
        new_records=json.loads((Path(work)/"records.json").read_text())["records"]
        fields=("title","source_state","publisher_reported","platforms_reported","source_notes","source_links","release_date_raw","shutdown_date_raw","homepage_reported","single_player_risk_reported","subscription_reported")
        key=lambda r: json.dumps({k:r.get(k) for k in fields},ensure_ascii=False,sort_keys=True)
        a,b=Counter(map(key,old_records)),Counter(map(key,new_records))
        report=root/"pipeline/export"/"revision-review.json"
        report.parent.mkdir(exist_ok=True)
        report.write_text(json.dumps({"old_revision":old_rev,"new_revision":new_rev,"removed_or_changed":[json.loads(k) for k in (a-b).elements()],"added_or_changed":[json.loads(k) for k in (b-a).elements()]},ensure_ascii=False,indent=2))
        print("Review detailed changes:",report)
        if args.approve_revision!=new_rev:
            sys.exit(f"Revision {old_rev} -> {new_rev} held for review. Review source history and reconcile evidence; then pass --approve-revision {new_rev}.")
    if args.approve_revision is not None and args.approve_revision!=new_rev:
        sys.exit("Approved revision does not match staged source.")
    # Refuse incomplete profile exports before replacing any existing files.
    records=json.loads((Path(work)/"records.json").read_text())["records"]
    profiles=json.loads((Path(work)/"profiles.json").read_text())["profiles"]
    if len(records)!=len(profiles) or {r["record_id"] for r in records}!={p["source_record_id"] for p in profiles}:
        sys.exit("Incomplete record/profile join")
    for name in ("records.json", "profiles.json", "manifest.json", "evidence.json", "v02_stats.json"):
        shutil.copyfile(Path(work) / name, root / "dataset" / name)
    (root / "pipeline/export").mkdir(exist_ok=True)
    for name in ("enrichment_queue.csv", "enrichment_queue.json"):
        shutil.copyfile(Path(work) / name, root / "pipeline/export" / name)
print("Staged. Validate before publishing. Restart app only after successful publication.")
