"""Preservation observatory: reproducible ingestion, review queue, and open exports.

Python 3.10+ standard library. Run `python tracker.py --help`.
Source assertions are not independent verification of game playability.
"""
from __future__ import annotations
import argparse
import collections
import csv
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import random
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = Path(__file__).resolve().parent
API = "https://stopkillinggames.wiki.gg/api.php"
PAGE = "https://stopkillinggames.wiki.gg/wiki/Dead_game_list"
LICENSE = "CC-BY-SA-4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
WD_ENDPOINT = "https://query.wikidata.org/sparql"
HEADER = ["State", "Single Player at risk", "Subscription (Pay to Play)", "Game", "Publisher",
          "Platform(s)", "Release date", "Death date", "Home page", "Notes"]
STATES = {"At Risk", "Dead", "Fan-Preserved", "Fan-Resurrected", "Dev-Preserved"}
PROPERTIES = {"P577": "release_dates", "P178": "developers", "P123": "publishers",
              "P400": "platforms", "P404": "game_modes", "P1733": "steam_ids",
              "P2725": "gog_ids", "P6337": "pcgamingwiki_ids"}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS snapshot(
 revision INTEGER PRIMARY KEY, fetched_at TEXT NOT NULL, sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL, license TEXT NOT NULL, total INTEGER NOT NULL,
 pc_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS source_record(
 revision INTEGER NOT NULL REFERENCES snapshot(revision), row_number INTEGER NOT NULL,
 title TEXT NOT NULL, state TEXT NOT NULL, publisher TEXT NOT NULL, platforms TEXT NOT NULL,
 pc_related INTEGER NOT NULL CHECK(pc_related IN (0,1)), player_risk TEXT NOT NULL,
 subscription TEXT NOT NULL, release_raw TEXT NOT NULL, release_date TEXT, release_precision TEXT,
 shutdown_raw TEXT NOT NULL, shutdown_date TEXT, shutdown_precision TEXT,
 homepage TEXT NOT NULL, notes TEXT NOT NULL, links_json TEXT NOT NULL,
 source_row_json TEXT NOT NULL, row_sha256 TEXT NOT NULL,
 PRIMARY KEY (revision,row_number)
);
CREATE INDEX IF NOT EXISTS source_record_pc ON source_record(revision,pc_related,state);
CREATE TABLE IF NOT EXISTS match_run(
 id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES snapshot(revision),
 fetched_at TEXT NOT NULL, sample_size INTEGER NOT NULL, query_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS match_candidate(
 run_id INTEGER NOT NULL REFERENCES match_run(id), title TEXT NOT NULL, qid TEXT NOT NULL,
 metadata_json TEXT NOT NULL, PRIMARY KEY(run_id,title,qid)
);
CREATE TABLE IF NOT EXISTS match_attempt(
 run_id INTEGER NOT NULL REFERENCES match_run(id), title TEXT NOT NULL,
 candidate_count INTEGER NOT NULL, PRIMARY KEY(run_id,title)
);
CREATE TABLE IF NOT EXISTS review(
 revision INTEGER NOT NULL, row_number INTEGER NOT NULL, qid TEXT NOT NULL,
 decision TEXT NOT NULL CHECK(decision IN ('confirmed','rejected')),
 evidence_url TEXT NOT NULL, note TEXT NOT NULL, reviewed_at TEXT NOT NULL,
 PRIMARY KEY(revision,row_number,qid), FOREIGN KEY(revision,row_number)
 REFERENCES source_record(revision,row_number)
);
"""

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def digest(value: bytes):
    return hashlib.sha256(value).hexdigest()

def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        source=urllib.parse.urlsplit(req.full_url)
        target=urllib.parse.urlsplit(newurl)
        if target.scheme!="https" or (source.scheme,source.netloc)!=(target.scheme,target.netloc):
            raise urllib.error.HTTPError(req.full_url,code,"Cross-origin redirect refused",headers,fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request_json(url, params, contact, attempts=3):
    if url not in (API, WD_ENDPOINT):
        raise ValueError("Unapproved ingestion API")
    if not isinstance(contact,str) or not contact.strip() or len(contact)>256 or any(ord(c)<32 or ord(c)==127 for c in contact):
        raise ValueError("Invalid API contact")
    opener=urllib.request.build_opener(SameOriginRedirect())
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                    headers={"User-Agent": f"GamePreservationObservatory/0.1 ({contact})",
                                             "Accept": "application/json"})
    for n in range(attempts):
        try:
            with opener.open(request, timeout=30) as response:
                raw = response.read(12_000_001)
            if len(raw) > 12_000_000:
                raise ValueError("Response exceeds safety limit")
            obj = json.loads(raw)
            if "error" in obj:
                raise ValueError(f"API error: {obj['error']}")
            return obj
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503, 504) or n == attempts-1:
                raise
            delay = e.headers.get("Retry-After")
            time.sleep(min(60, int(delay)) if delay and delay.isdigit() else 2**(n+1))
        except (TimeoutError, urllib.error.URLError):
            if n == attempts-1:
                raise
            time.sleep(2**(n+1))
    raise RuntimeError("Unreachable")

def safe_link(href):
    if not isinstance(href, str) or not href or len(href) > 4096:
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == "\\" for c in href):
        return None
    try:
        # Reject malformed absolute URLs before urljoin can repair them.
        if href.lower().startswith(("http:", "https:")) and not re.match(r"^https?://[^/?#]+", href):
            return None
        absolute = urllib.parse.urljoin(PAGE, href)
        u = urllib.parse.urlsplit(absolute)
        _ = u.port  # validates malformed ports
        return absolute if u.scheme in ("http", "https") and u.hostname and "@" not in u.netloc else None
    except ValueError:
        return None

class ListParser(HTMLParser):
    """Fail closed on schema drift, spans or nested tables; preserve text and hyperlinks."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = False
        self.found = False
        self.rows = []
        self.row = None
        self.cell = None
        self.links = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            if self.active:
                raise ValueError("Unexpected nested table")
            if attrs.get("id") == "dead-game-table":
                if self.found:
                    raise ValueError("Duplicate target table")
                self.active = self.found = True
        if not self.active:
            return
        if tag == "tr":
            if self.row is not None:
                raise ValueError("Nested row")
            self.row = []
        elif tag in ("td", "th"):
            if self.row is None or self.cell is not None:
                raise ValueError("Unexpected cell")
            if any(attrs.get(a, "1") != "1" for a in ("colspan", "rowspan")):
                raise ValueError("Table span not supported")
            self.cell, self.links = [], []
        elif tag in ("br", "p", "li") and self.cell is not None:
            self.cell.append(" ")
        elif tag == "a" and self.cell is not None:
            u = safe_link(attrs.get("href"))
            if u and u not in self.links:
                self.links.append(u)
    def handle_data(self, data):
        if self.active and self.cell is not None:
            self.cell.append(data)
    def handle_endtag(self, tag):
        if not self.active:
            return
        if tag in ("td", "th"):
            if self.cell is None:
                raise ValueError("Unbalanced cell")
            self.row.append((" ".join("".join(self.cell).split()), self.links))
            self.cell = self.links = None
        elif tag == "tr":
            if self.row is None or self.cell is not None:
                raise ValueError("Unbalanced row")
            self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            self.active = False

def parse_table(body):
    p = ListParser()
    p.feed(body)
    p.close()
    if not p.found or p.active or not p.rows or [c[0] for c in p.rows[0]] != HEADER:
        raise ValueError("Expected dead-game-table header not found")
    rows = []
    for i, cells in enumerate(p.rows[1:], 1):
        if len(cells) != len(HEADER):
            raise ValueError(f"Row {i} has {len(cells)} cells")
        values = [x[0] for x in cells]
        if values[0] not in STATES or not values[3] or not values[5]:
            raise ValueError(f"Unexpected state or missing title/platform at row {i}")
        rows.append((values, [x[1] for x in cells]))
    if not rows:
        raise ValueError("No data rows")
    return rows

def parse_date(raw):
    """No guessed dates. Return normalized ISO reduced precision or null."""
    raw = raw.strip()
    for pat, precision in [(r"(\d{4})", "year"), (r"(\d{4})-(\d{2})", "month"),
                           (r"(\d{4})-(\d{2})-(\d{2})", "day")]:
        m = re.fullmatch(pat, raw)
        if m:
            parts = [int(x) for x in m.groups()]
            try:
                dt.date(*(parts + [1]*(3-len(parts))))
                return raw, precision
            except ValueError:
                return None, None
    m = re.fullmatch(r"(\d{4})(?:-\?\?-\?\?|\-\?\?)", raw)
    if m: return parse_date(m[1])
    m = re.fullmatch(r"(\d{4}-\d{2})-\?\?", raw)
    if m: return parse_date(m[1])
    return None, None

def yn(raw):
    return {"yes": "yes", "no": "no"}.get(raw.casefold(), "unknown")

def is_pc(platforms):
    return bool(re.search(r"\b(?:pc|windows)\b", platforms, re.I))

def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db

def ingest(db, payload, rights, fetched_at=None):
    info = rights["query"]["rightsinfo"]
    if info.get("url", "").rstrip("/") != LICENSE_URL.rstrip("/"):
        raise ValueError("Unexpected license; stop before ingestion")
    parsed = payload["parse"]
    revision = int(parsed["revid"])
    content = parsed["text"]["*"]
    rows = parse_table(content)
    # Semantic table checksum, not full HTML, avoiding irrelevant rendering noise.
    checksum = digest(compact(rows).encode())
    prev = db.execute("SELECT * FROM snapshot WHERE revision=?", (revision,)).fetchone()
    if prev:
        if prev["sha256"] != checksum:
            raise ValueError("Same revision returned different table content; investigate")
        return {"revision": revision, "inserted": 0, "total": prev["total"], "pc_count": prev["pc_count"], "idempotent": True}
    pc_count = sum(is_pc(v[5]) for v, _ in rows)
    if pc_count == 0:
        raise ValueError("No PC-related rows; check source schema")
    previous = db.execute("SELECT total FROM snapshot ORDER BY revision DESC LIMIT 1").fetchone()
    if previous and len(rows) < previous["total"] * .8:
        raise ValueError("More than 20% row loss; investigate before publishing")
    with db:
        db.execute("INSERT INTO snapshot VALUES (?,?,?,?,?,?,?)",
                   (revision, fetched_at or now(), checksum, PAGE, LICENSE, len(rows), pc_count))
        for i, (v, links) in enumerate(rows, 1):
            state, risk, sub, title, pub, platforms, release, shutdown, home, notes = v
            rd, rp = parse_date(release)
            sd, sp = parse_date(shutdown)
            raw = compact({"cells": v, "links": links})
            db.execute("INSERT INTO source_record VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (revision, i, title, state, pub, platforms, int(is_pc(platforms)), yn(risk), yn(sub),
                        release, rd, rp, shutdown, sd, sp, home, notes, compact(links), raw, digest(raw.encode())))
    return {"revision": revision, "inserted": len(rows), "total": len(rows), "pc_count": pc_count, "idempotent": False}

def latest(db):
    row = db.execute("SELECT * FROM snapshot ORDER BY revision DESC LIMIT 1").fetchone()
    if not row:
        raise ValueError("No snapshot. Run ingest first.")
    return dict(row)

def sample_titles(db, revision, count):
    # Deterministic round-robin sample of source-state strata; not representative of the industry.
    groups = collections.defaultdict(list)
    for r in db.execute("SELECT DISTINCT title,state FROM source_record WHERE revision=? AND pc_related=1 ORDER BY title,state", (revision,)):
        groups[r["state"]].append(r["title"])
    rng = random.Random(20261222)
    for g in groups.values():
        rng.shuffle(g)
    chosen = []
    while len(chosen) < count and any(groups.values()):
        for state in sorted(groups):
            while groups[state]:
                title = groups[state].pop()
                if title not in chosen:
                    chosen.append(title)
                    break
            if len(chosen) == count: break
    return chosen

def make_query(titles):
    def lit(s):
        return json.dumps(s, ensure_ascii=False)
    pairs = " ".join(f"({lit(t)} {lit(x)}@en)" for t in titles
                     for x in sorted({t, t.replace("’", "'")}))
    props = " ".join("wdt:"+p for p in PROPERTIES)
    return ("SELECT DISTINCT ?title ?game ?p ?value WHERE { VALUES (?title ?label) { " + pairs
            + " } ?game rdfs:label ?label; wdt:P31/wdt:P279* wd:Q7889. OPTIONAL { VALUES ?p { "
            + props + " } ?game ?p ?value. } }")

def match(db, contact, count=100):
    rev = latest(db)["revision"]
    titles = sample_titles(db, rev, count)
    candidates = {t: {} for t in titles}
    queries = []
    for start in range(0,len(titles),25):
        query = make_query(titles[start:start+25])
        queries.append(query)
        obj = request_json(WD_ENDPOINT, {"query":query,"format":"json"}, contact)
        for b in obj["results"]["bindings"]:
            t = b["title"]["value"]
            if t not in candidates:
                raise ValueError("Unexpected title from Wikidata")
            qid = b["game"]["value"].rsplit("/",1)[-1]
            if not re.fullmatch(r"Q\d+", qid):
                raise ValueError("Unexpected Wikidata ID")
            d = candidates[t].setdefault(qid, {})
            p = b.get("p",{}).get("value","").rsplit("/",1)[-1]
            if p in PROPERTIES:
                d.setdefault(PROPERTIES[p],set()).add(b["value"]["value"])
        if start+25<len(titles): time.sleep(1)
    with db:
        rid = db.execute("INSERT INTO match_run(revision,fetched_at,sample_size,query_hash) VALUES(?,?,?,?)",
                         (rev, now(), len(titles), digest("\n".join(queries).encode()))).lastrowid
        for t, matches in candidates.items():
            db.execute("INSERT INTO match_attempt VALUES(?,?,?)",(rid,t,len(matches)))
            for qid, vals in matches.items():
                db.execute("INSERT INTO match_candidate VALUES(?,?,?,?)",
                           (rid,t,qid,compact({k:sorted(v) for k,v in vals.items()})))
    return {"run_id":rid,"sample_size":len(titles),
            "unique":sum(len(c)==1 for c in candidates.values()),
            "ambiguous":sum(len(c)>1 for c in candidates.values()),
            "unmatched":sum(not c for c in candidates.values()),
            "verified":0}

def stats(db):
    snap = latest(db)
    rev = snap["revision"]
    rows = list(db.execute("SELECT * FROM source_record WHERE revision=? AND pc_related=1",(rev,)))
    state = collections.Counter(r["state"] for r in rows)
    keys = [(r["title"].casefold(),r["publisher"].casefold(),r["platforms"].casefold()) for r in rows]
    result = {"snapshot":snap,"source_states":dict(state),
              "pc_rows":len(rows),"distinct_title_strings":len({r["title"].casefold() for r in rows}),
              "duplicate_title_publisher_platform_rows":len(keys)-len(set(keys)),
              "populated":{"release_raw":sum(bool(r["release_raw"]) for r in rows),
                           "release_normalized":sum(bool(r["release_date"]) for r in rows),
                           "shutdown_raw":sum(bool(r["shutdown_raw"]) for r in rows),
                           "shutdown_normalized":sum(bool(r["shutdown_date"]) for r in rows),
                           "notes":sum(bool(r["notes"]) for r in rows),
                           "homepage":sum(bool(r["homepage"]) for r in rows)},
              "independently_verified_playability":0}
    run = db.execute("SELECT * FROM match_run WHERE revision=? ORDER BY id DESC LIMIT 1",(rev,)).fetchone()
    if run:
        a = list(db.execute("SELECT candidate_count FROM match_attempt WHERE run_id=?",(run["id"],)))
        result["matching"]={**dict(run),"unique":sum(x[0]==1 for x in a),
                            "ambiguous":sum(x[0]>1 for x in a),"unmatched":sum(x[0]==0 for x in a),
                            "confirmed_links":db.execute("SELECT COUNT(*) FROM review WHERE revision=? AND decision='confirmed'",(rev,)).fetchone()[0]}
    return result

def changes(db):
    revisions = [x[0] for x in db.execute("SELECT revision FROM snapshot ORDER BY revision DESC LIMIT 2")]
    if len(revisions)<2:
        return {"current_revision":revisions[0] if revisions else None,"comparison_available":False}
    def counter(rev):
        return collections.Counter(r[0] for r in db.execute("SELECT row_sha256 FROM source_record WHERE revision=? AND pc_related=1",(rev,)))
    current, previous = map(counter,revisions)
    return {"current_revision":revisions[0],"previous_revision":revisions[1],"comparison_available":True,
            "added_or_changed_rows":sum((current-previous).values()),
            "removed_or_changed_rows":sum((previous-current).values()),
            "unchanged_rows":sum((current&previous).values()),
            "note":"Multiset snapshot difference; not inferred game shutdown events."}

def review(db, revision, row_number, qid, decision, evidence, note):
    if not safe_link(evidence) or not evidence.startswith(("http://","https://")) or not note.strip():
        raise ValueError("Absolute HTTP(S) evidence URL and rationale required")
    if decision not in ("confirmed","rejected") or not re.fullmatch(r"Q\d+",qid):
        raise ValueError("Invalid decision or QID")
    rec=db.execute("SELECT title FROM source_record WHERE revision=? AND row_number=?",(revision,row_number)).fetchone()
    if not rec: raise ValueError("Record not found")
    candidate = db.execute("""SELECT 1 FROM match_candidate c JOIN match_run r ON c.run_id=r.id
        WHERE r.revision=? AND c.title=? AND c.qid=?""",(revision,rec["title"],qid)).fetchone()
    if not candidate: raise ValueError("Not a recorded candidate for this row")
    with db:
        if decision=="confirmed" and db.execute("SELECT 1 FROM review WHERE revision=? AND row_number=? AND decision='confirmed' AND qid<>?",(revision,row_number,qid)).fetchone():
            raise ValueError("Another QID is confirmed; reject it first")
        db.execute("INSERT INTO review VALUES(?,?,?,?,?,?,?) ON CONFLICT(revision,row_number,qid) DO UPDATE SET decision=excluded.decision,evidence_url=excluded.evidence_url,note=excluded.note,reviewed_at=excluded.reviewed_at",
                   (revision,row_number,qid,decision,evidence,note,now()))

def export(db, out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    snap=latest(db)
    rev=snap["revision"]
    source_revision_url=f"{PAGE}?oldid={rev}"
    records=[]
    for r in db.execute("SELECT * FROM source_record WHERE revision=? AND pc_related=1 ORDER BY row_number",(rev,)):
        confirmed=db.execute("SELECT qid,evidence_url,note,reviewed_at FROM review WHERE revision=? AND row_number=? AND decision='confirmed'",(rev,r["row_number"])).fetchone()
        records.append({
            "record_id": f"skg:{rev}:{r['row_number']}", "source_revision":rev,"source_row":r["row_number"],
            "title":r["title"], "publisher_reported":r["publisher"], "platforms_reported":r["platforms"],
            "source_state":r["state"],"single_player_risk_reported":r["player_risk"],
            "subscription_reported":r["subscription"],"release_date_raw":r["release_raw"],
            "release_date":r["release_date"],"release_precision":r["release_precision"],
            "shutdown_date_raw":r["shutdown_raw"],"shutdown_date":r["shutdown_date"],"shutdown_precision":r["shutdown_precision"],
            "homepage_reported":r["homepage"],"source_notes":r["notes"],"source_links":json.loads(r["links_json"]),
            "scope":"source_row_not_verified_pc_release","claim_status":"source_reported_unverified",
            "pc_playability":"unknown","commercial_availability":"unknown","official_pc_server_status":"unknown",
            "wikidata_identity":dict(confirmed) if confirmed else None,
            "source_url":source_revision_url,"source_license":LICENSE,"retrieved_at":snap["fetched_at"]})
    manifest={"title":"PC-related preservation source records","record_count":len(records), "source":"Stop Killing Games Wiki — Dead game list",
        "attribution":"Stop Killing Games Wiki contributors; source revision and history linked below.",
        "source_url":source_revision_url,"source_history":f"{PAGE}?action=history",
        "license":LICENSE,"license_url":LICENSE_URL,
        "changes":"Filtered platform text for PC/Windows, normalized whitespace and selected date/boolean values, added row IDs, provenance and explicit unknowns. No independent playability verification.",
        "generated_from":snap,"wikidata_license":"CC0-1.0; only reviewed identity links may enter public records",
        "warning":"Rows can describe multiple releases or only specific modes. Source state and dates may be stale, incorrect, or not specific to PC. No game files or artwork included."}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"records.json").write_text(json.dumps({"manifest":manifest,"records":records},ensure_ascii=False,indent=2),encoding="utf-8")
    # CSV formula injection defense (spreadsheet display only); exact source strings in JSON.
    def cell(v):
        if v is None:return ""
        if isinstance(v,(dict,list)):v=compact(v)
        if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")):return "'"+v
        return v
    with (out/"records.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows({k:cell(v) for k,v in rec.items()} for rec in records)
    run=db.execute("SELECT id FROM match_run WHERE revision=? ORDER BY id DESC LIMIT 1",(rev,)).fetchone()
    queue=[]
    if run:
        for a in db.execute("SELECT * FROM match_attempt WHERE run_id=? ORDER BY title",(run[0],)):
            cand=[{"qid":c["qid"],"metadata":json.loads(c["metadata_json"])} for c in db.execute(
                "SELECT * FROM match_candidate WHERE run_id=? AND title=? ORDER BY qid",(run[0],a["title"]))]
            for r in db.execute("SELECT row_number,title,publisher,platforms,release_raw FROM source_record WHERE revision=? AND pc_related=1 AND title=?",(rev,a["title"])):
                decisions=[dict(x) for x in db.execute("SELECT qid,decision,evidence_url,note,reviewed_at FROM review WHERE revision=? AND row_number=?",(rev,r["row_number"]))]
                queue.append({"revision":rev,**dict(r),"match_status":"unique_candidate" if len(cand)==1 else "ambiguous" if cand else "no_exact_match",
                              "candidates":cand,"decisions":decisions})
    (out/"review_queue.json").write_text(json.dumps({"license":LICENSE,"candidate_metadata_license":"CC0-1.0","source":manifest,"rows":queue},ensure_ascii=False,indent=2),encoding="utf-8")
    with (out/"review_queue.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields=["revision","row_number","title","publisher","platforms","release_raw","match_status","candidate_ids","candidate_urls","decision","source_url"]
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for r in queue:
            ids=[c["qid"] for c in r["candidates"]]
            item={k:r[k] for k in fields[:7]}
            item.update(candidate_ids=" | ".join(ids),candidate_urls=" | ".join("https://www.wikidata.org/wiki/"+q for q in ids),
                        decision=" | ".join(x["qid"]+":"+x["decision"] for x in r["decisions"]),source_url=source_revision_url)
            writer.writerow({k:cell(v) for k,v in item.items()})
    (out/"stats.json").write_text(json.dumps(stats(db),ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"changes.json").write_text(json.dumps(changes(db),ensure_ascii=False,indent=2),encoding="utf-8")
    return {"exported_pc_rows":len(records),"review_queue_rows":len(queue),"directory":str(out)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=BASE/"data"/"tracker.sqlite")
    sub=parser.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("ingest"); p.add_argument("--contact",required=True); p.add_argument("--snapshot-dir",type=Path,default=BASE/"data"/"source")
    p=sub.add_parser("import-snapshot"); p.add_argument("--payload",type=Path,required=True); p.add_argument("--rights",type=Path,required=True)
    p=sub.add_parser("match"); p.add_argument("--contact",required=True); p.add_argument("--count",type=int,default=100)
    p=sub.add_parser("export"); p.add_argument("--out",type=Path,default=BASE/"export")
    sub.add_parser("stats"); sub.add_parser("changes")
    p=sub.add_parser("review"); p.add_argument("--revision",type=int,required=True);p.add_argument("--row",type=int,required=True);p.add_argument("--qid",required=True);p.add_argument("--decision",choices=("confirmed","rejected"),required=True);p.add_argument("--evidence",required=True);p.add_argument("--note",required=True)
    a=parser.parse_args()
    db=connect(a.db)
    try:
        if a.cmd=="ingest":
            rights=request_json(API,{"action":"query","meta":"siteinfo","siprop":"rightsinfo","format":"json"},a.contact)
            payload=request_json(API,{"action":"parse","page":"Dead game list","prop":"revid|text","format":"json"},a.contact)
            result=ingest(db,payload,rights)
            a.snapshot_dir.mkdir(parents=True,exist_ok=True)
            for name,obj in [(f"rev-{result['revision']}.json",payload),(f"rev-{result['revision']}-rights.json",rights)]:
                path=a.snapshot_dir/name
                if not path.exists():path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
        elif a.cmd=="import-snapshot":result=ingest(db,json.loads(a.payload.read_text(encoding="utf-8")),json.loads(a.rights.read_text(encoding="utf-8")))
        elif a.cmd=="match":
            if not 1<=a.count<=250:parser.error("--count must be 1..250")
            result=match(db,a.contact,a.count)
        elif a.cmd=="export":result=export(db,a.out)
        elif a.cmd=="stats":result=stats(db)
        elif a.cmd=="changes":result=changes(db)
        elif a.cmd=="review":
            review(db,a.revision,a.row,a.qid,a.decision,a.evidence,a.note);result={"review_saved":True}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:db.close()

if __name__=="__main__":main()
