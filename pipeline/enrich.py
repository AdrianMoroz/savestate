"""v0.2: scope-aware Wikidata candidate generation and preservation evidence.

The original v0.1 tracker and database are retained. Run this CLI for the
additive schema, enhanced sample, evidence review, and v0.2 exports.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, re, sqlite3, time
from pathlib import Path
from urllib.parse import urlsplit, unquote
import tracker as t

BASE=Path(__file__).parent
VERSION="scope-alias-id-v2"
PROPS={**t.PROPERTIES,"P1324":"repositories","P275":"software_licenses"}
SCOPES=re.compile(r"\s*\((?:online services?|online multiplayer(?: only)?|multiplayer(?: only)?|pc(?: revival, online services)?|windows|previously known as [^()]+)\)\s*$",re.I)
SCHEMA="""
CREATE TABLE IF NOT EXISTS release_candidate(
 id TEXT PRIMARY KEY, revision INTEGER NOT NULL, row_number INTEGER NOT NULL,
 title TEXT NOT NULL, platform TEXT NOT NULL CHECK(platform IN ('PC','Windows')),
 edition TEXT NOT NULL DEFAULT 'unknown', region TEXT NOT NULL DEFAULT 'unknown',
 store TEXT NOT NULL DEFAULT 'unknown', scope_status TEXT NOT NULL DEFAULT 'provisional',
 FOREIGN KEY(revision,row_number) REFERENCES source_record(revision,row_number)
);
CREATE TABLE IF NOT EXISTS identifier_hint(
 release_id TEXT NOT NULL REFERENCES release_candidate(id), namespace TEXT NOT NULL,
 identifier TEXT NOT NULL, evidence_url TEXT NOT NULL,
 PRIMARY KEY(release_id,namespace,identifier,evidence_url)
);
CREATE TABLE IF NOT EXISTS enrichment_run(
 id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES snapshot(revision),
 method TEXT NOT NULL, baseline_id INTEGER, fetched_at TEXT NOT NULL,
 sample_size INTEGER NOT NULL, query_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrichment_query(
 run_id INTEGER NOT NULL REFERENCES enrichment_run(id), ordinal INTEGER NOT NULL,
 sparql TEXT NOT NULL, PRIMARY KEY(run_id,ordinal)
);
CREATE TABLE IF NOT EXISTS enrichment_attempt(
 run_id INTEGER NOT NULL REFERENCES enrichment_run(id), title TEXT NOT NULL,
 candidate_count INTEGER NOT NULL, PRIMARY KEY(run_id,title)
);
CREATE TABLE IF NOT EXISTS enrichment_candidate(
 run_id INTEGER NOT NULL REFERENCES enrichment_run(id), title TEXT NOT NULL, qid TEXT NOT NULL,
 methods_json TEXT NOT NULL, metadata_json TEXT NOT NULL,
 PRIMARY KEY(run_id,title,qid)
);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, publisher TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN('publisher','developer','restoration_project','independent_test')),
 publication_date TEXT, accessed_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observation(
 id TEXT PRIMARY KEY, release_id TEXT NOT NULL REFERENCES release_candidate(id),
 dimension TEXT NOT NULL, value TEXT NOT NULL, scope TEXT NOT NULL,
 effective_date TEXT, date_precision TEXT,
 evidence_id TEXT NOT NULL REFERENCES evidence(id), rationale TEXT NOT NULL,
 verification TEXT NOT NULL CHECK(verification IN('reviewed_documentary','reviewed_hands_on','pending')),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_variant(
 id TEXT PRIMARY KEY, release_id TEXT NOT NULL REFERENCES release_candidate(id),
 name TEXT NOT NULL, platform TEXT NOT NULL, edition TEXT NOT NULL,
 store TEXT NOT NULL, region TEXT NOT NULL, identifier_namespace TEXT, identifier TEXT,
 scope_status TEXT NOT NULL DEFAULT 'documented_scope'
);
CREATE TABLE IF NOT EXISTS observation_variant(
 observation_id TEXT PRIMARY KEY REFERENCES observation(id),
 variant_id TEXT NOT NULL REFERENCES release_variant(id)
);
CREATE TABLE IF NOT EXISTS identity_decision(
 id INTEGER PRIMARY KEY, release_id TEXT NOT NULL REFERENCES release_candidate(id),
 run_id INTEGER NOT NULL REFERENCES enrichment_run(id), qid TEXT NOT NULL,
 decision TEXT NOT NULL CHECK(decision IN('confirmed','rejected')),
 evidence_url TEXT NOT NULL, rationale TEXT NOT NULL, decided_at TEXT NOT NULL
);
"""
DIMENSIONS={
 "commercial_availability":{"delisting_announced","delisted_reported","available_reported"},
 "official_service":{"shutdown_announced","retired_reported","operational_reported"},
 "offline_play":{"online_required_reported","offline_mode_released","offline_mode_announced","offline_test_passed","offline_test_failed"},
 "authentication":{"online_account_required_reported","initial_activation_required_reported","no_account_required_reported"},
 "community_restoration":{"release_announced","project_operational_reported","project_in_development"},
 "developer_preservation":{"private_server_edition_released","offline_mode_released","self_hosting_released","end_of_life_plan_announced"},
 "source_code":{"released_reported","partial_release_reported"}
}
def db_open(path):
    db=t.connect(path);db.executescript(SCHEMA);return db

def target_id(revision,row):return f"pc:{revision}:{row}"

def variants(title):
    """Preserve edition/year markers. Remove only recognized service-scope annotations."""
    options={title:"exact"}
    apost=title.replace("’","'")
    if apost!=title:options[apost]="punctuation"
    base=apost
    m=re.search(r"\(previously known as ([^()]+)\)\s*$",base,re.I)
    if m:options[m.group(1).strip()]="declared_former_name"
    while (stripped:=SCOPES.sub("",base))!=base:
        base=stripped
        if base.strip(): options[base.strip()]="scope_stripped"
    if " / " in base:
        for alt in base.split(" / "):
            if alt.strip():options.setdefault(alt.strip(),"source_alternative")
    return options

def identifiers(url):
    """Only direct store/community URL patterns. Notes links are hints, not identity proof."""
    try:u=urlsplit(url)
    except ValueError:return []
    if u.scheme not in ("http","https") or u.username or u.password:return []
    host=(u.hostname or "").lower()
    if host in {"store.steampowered.com","steamcommunity.com"}:
        m=re.match(r"^/app/(\d+)(?:/|$)",u.path)
        if m:return [("steam",m[1])]
    if host in {"gog.com","www.gog.com"}:
        m=re.match(r"^/(?:[a-z]{2}/)?game/([a-zA-Z0-9_\-]+)(?:/|$)",unquote(u.path))
        if m:return [("gog",m[1])]
    return []

def stage(db):
    rev=t.latest(db)["revision"];count=0
    with db:
        for row in db.execute("SELECT * FROM source_record WHERE revision=? AND pc_related=1",(rev,)):
            rid=target_id(rev,row["row_number"])
            platform="Windows" if re.search(r"\bWindows\b",row["platforms"],re.I) else "PC"
            db.execute("INSERT OR IGNORE INTO release_candidate(id,revision,row_number,title,platform) VALUES(?,?,?,?,?)",
                       (rid,rev,row["row_number"],row["title"],platform))
            count+=1
            for cell in json.loads(row["links_json"]):
                for url in cell:
                    for ns,val in identifiers(url):
                        db.execute("INSERT OR IGNORE INTO identifier_hint VALUES(?,?,?,?)",(rid,ns,val,url))
    return {"revision":rev,"provisional_release_candidates":count,
            "identifier_hints":db.execute("SELECT count(*) FROM identifier_hint h JOIN release_candidate r ON r.id=h.release_id WHERE r.revision=?",(rev,)).fetchone()[0],
            "rows_with_identifier_hints":db.execute("SELECT count(DISTINCT h.release_id) FROM identifier_hint h JOIN release_candidate r ON r.id=h.release_id WHERE r.revision=?",(rev,)).fetchone()[0]}

def make_query(titles,hints):
    lit=lambda s:json.dumps(s,ensure_ascii=False)
    pairs=" ".join(f"({lit(title)} {lit(label)}@en {lit(method)})"
                   for title in titles for label,method in variants(title).items())
    clauses=["{ VALUES (?title ?term ?method) { "+pairs+" } ?game rdfs:label ?term. }",
             "{ VALUES (?title ?term ?variant) { "+pairs+" } ?game skos:altLabel ?term. BIND(CONCAT('alias:',?variant) AS ?method) }"]
    for ns,prop in [("steam","P1733"),("gog","P2725")]:
        values=" ".join(f"({lit(title)} {lit(v if ns=='steam' else 'game/'+v)})"
                        for title in titles for n,v in sorted(hints.get(title,[])) if n==ns)
        if values:clauses.append("{ VALUES (?title ?term) { "+values+" } ?game wdt:"+prop+" ?term. BIND("+lit(ns+"_source_id")+" AS ?method) }")
    return ("SELECT DISTINCT ?title ?game ?method ?term WHERE { { "+" UNION ".join(clauses)+
            " } ?game wdt:P31/wdt:P279* wd:Q7889. }")

def prop_query(qids):
    return "SELECT DISTINCT ?game ?p ?value WHERE { VALUES ?game { "+" ".join("wd:"+q for q in qids)+" } VALUES ?p { "+" ".join("wdt:"+p for p in PROPS)+" } ?game ?p ?value. }"

def latest_baseline(db,rev):
    return db.execute("SELECT * FROM match_run WHERE revision=? ORDER BY id LIMIT 1",(rev,)).fetchone()

def run_match(db,contact,count=100,offline=False):
    if not 1<=count<=2000:raise ValueError("Count must be 1..2000")
    st=stage(db);rev=st["revision"];baseline=latest_baseline(db,rev)
    if baseline:
        titles=[x[0] for x in db.execute("SELECT title FROM match_attempt WHERE run_id=? ORDER BY title",(baseline["id"],))]
        if count<len(titles):
            raise ValueError(f"Existing baseline has {len(titles)} titles; use at least that count")
        if count>len(titles):
            extra=t.sample_titles(db,rev,count)
            titles.extend(x for x in extra if x not in titles)
            titles=titles[:count]
    else:titles=t.sample_titles(db,rev,count)
    matches={title:{} for title in titles};hints=collections.defaultdict(set);queries=[]
    for h in db.execute("SELECT r.title,h.namespace,h.identifier FROM identifier_hint h JOIN release_candidate r ON r.id=h.release_id WHERE r.revision=?",(rev,)):
        hints[h["title"]].add((h["namespace"],h["identifier"]))
    def candidate(title,qid):
        if title not in matches or not re.fullmatch(r"Q\d+",qid):raise ValueError("Unexpected candidate")
        return matches[title].setdefault(qid,{"methods":set(),"metadata":{}})
    if baseline:
        for c in db.execute("SELECT * FROM match_candidate WHERE run_id=?",(baseline["id"],)):
            if c["title"] not in matches:continue
            d=candidate(c["title"],c["qid"]);d["methods"].add("v0.1_exact")
            d["metadata"].update(json.loads(c["metadata_json"]))
    if not offline:
        for i in range(0,len(titles),20):
            q=make_query(titles[i:i+20],hints);queries.append(q)
            data=t.request_json(t.WD_ENDPOINT,{"query":q,"format":"json"},contact)
            for b in data["results"]["bindings"]:
                d=candidate(b["title"]["value"],b["game"]["value"].rsplit("/",1)[-1]);d["methods"].add(b["method"]["value"])
            print(f"Candidate batch {min(i+20,len(titles))}/{len(titles)}",flush=True)
            time.sleep(.8)
        qids=sorted({qid for c in matches.values() for qid in c});metadata=collections.defaultdict(lambda:collections.defaultdict(set))
        for i in range(0,len(qids),40):
            q=prop_query(qids[i:i+40]);queries.append(q)
            data=t.request_json(t.WD_ENDPOINT,{"query":q,"format":"json"},contact)
            for b in data["results"]["bindings"]:
                qid=b["game"]["value"].rsplit("/",1)[-1];prop=b["p"]["value"].rsplit("/",1)[-1]
                if prop in PROPS:metadata[qid][PROPS[prop]].add(b["value"]["value"])
            time.sleep(.8)
        for group in matches.values():
            for qid,v in group.items():
                for key,vals in metadata[qid].items():v["metadata"][key]=sorted(set(v["metadata"].get(key,[]))|vals)
    with db:
        rid=db.execute("INSERT INTO enrichment_run(revision,method,baseline_id,fetched_at,sample_size,query_hash) VALUES(?,?,?,?,?,?)",
                       (rev,VERSION if not offline else "baseline-replay-only",baseline["id"] if baseline else None,t.now(),len(titles),t.digest("\n".join(queries).encode()))).lastrowid
        for ordinal,query in enumerate(queries,1):db.execute("INSERT INTO enrichment_query VALUES(?,?,?)",(rid,ordinal,query))
        for title,group in matches.items():
            db.execute("INSERT INTO enrichment_attempt VALUES(?,?,?)",(rid,title,len(group)))
            for qid,v in group.items():db.execute("INSERT INTO enrichment_candidate VALUES(?,?,?,?,?)",
                     (rid,title,qid,t.compact(sorted(v["methods"])),t.compact(v["metadata"])))
    return report(db)

def candidate_score(metadata,methods,row,hints):
    """Explainable ordering, NOT a calibrated probability. No automatic confirmation."""
    signals=[];score=0
    if "exact" in methods or "v0.1_exact" in methods:score+=4;signals.append("exact title +4")
    elif any("alias" in m for m in methods):score+=2;signals.append("alias +2")
    elif methods:score+=2;signals.append("scope/variant +2")
    year=(row["release_date"] or "")[:4]
    years={x[:4] for x in metadata.get("release_dates",[]) if re.match(r"^\d{4}",x)}
    if year and year in years:score+=3;signals.append("source release year present +3")
    elif year and years:score-=3;signals.append("release year not present -3")
    ids={(n,str(v).removeprefix("game/")) for n,p in [("steam","steam_ids"),("gog","gog_ids")] for v in metadata.get(p,[])}
    if ids & set(hints):score+=5;signals.append("source store identifier overlap +5")
    return score,signals

def report(db):
    rev=t.latest(db)["revision"];st=stage(db);run=db.execute("SELECT * FROM enrichment_run WHERE revision=? ORDER BY id DESC LIMIT 1",(rev,)).fetchone()
    result={**st,"documented_observations":db.execute("SELECT count(*) FROM observation o JOIN release_candidate r ON r.id=o.release_id WHERE r.revision=? AND o.verification LIKE 'reviewed_%'",(rev,)).fetchone()[0],
            "profiles_with_documentary_evidence":db.execute("SELECT count(DISTINCT o.release_id) FROM observation o JOIN release_candidate r ON r.id=o.release_id WHERE r.revision=? AND o.verification LIKE 'reviewed_%'",(rev,)).fetchone()[0],
            "documented_release_variants":db.execute("SELECT count(*) FROM release_variant v JOIN release_candidate r ON r.id=v.release_id WHERE r.revision=?",(rev,)).fetchone()[0],
            "hands_on_observations":db.execute("SELECT count(*) FROM observation o JOIN release_candidate r ON r.id=o.release_id WHERE r.revision=? AND o.verification='reviewed_hands_on'",(rev,)).fetchone()[0]}
    if run:
        a={r["title"]:r["candidate_count"] for r in db.execute("SELECT * FROM enrichment_attempt WHERE run_id=?",(run["id"],))}
        b={r["title"]:r["candidate_count"] for r in db.execute("SELECT * FROM match_attempt WHERE run_id=?",(run["baseline_id"],))} if run["baseline_id"] else {}
        result["matching"]={**dict(run),"unique":sum(n==1 for n in a.values()),"ambiguous":sum(n>1 for n in a.values()),"unmatched":sum(n==0 for n in a.values()),
                            "with_candidate":sum(n>0 for n in a.values()),"baseline_with_candidate":sum(n>0 for n in b.values()) if b else None,
                            "paired_baseline_titles":len(b),"paired_enhanced_with_candidate":sum(a.get(k,0)>0 for k in b),
                            "newly_matched_titles":sum(b.get(k,1)==0 and n>0 for k,n in a.items()),
                            "confirmed_identity_links":db.execute("SELECT count(*) FROM (SELECT d.*,row_number() OVER(PARTITION BY release_id,qid ORDER BY id DESC) n FROM identity_decision d) d JOIN release_candidate r ON r.id=d.release_id WHERE n=1 AND decision='confirmed' AND r.revision=?",(rev,)).fetchone()[0]}
        for ns,key in [("steam","steam_ids"),("gog","gog_ids")]:
            result["matching"][ns+"_candidate_titles"]=len({c["title"] for c in db.execute("SELECT * FROM enrichment_candidate WHERE run_id=?",(run["id"],)) if json.loads(c["metadata_json"]).get(key)})
    return result

def validate_evidence(item):
    if not t.safe_link(item["url"]) or not item["url"].startswith(("https://","http://")):
        raise ValueError("Evidence URL must be absolute HTTP(S)")
    for f in ("title","publisher","scope","rationale"):
        if not item[f].strip():raise ValueError(f"Missing {f}")
    if item["dimension"] not in DIMENSIONS or item["value"] not in DIMENSIONS[item["dimension"]]:
        raise ValueError("Invalid dimension/value")
    if item["verification"]=="reviewed_hands_on" and item["kind"]!="independent_test":
        raise ValueError("Hands-on verification requires independent test evidence")
    v=item["variant"]
    for field in ("name","platform","edition","store","region"):
        if not isinstance(v.get(field),str) or not v[field].strip():raise ValueError("Missing variant scope field: "+field)
    if bool(v.get("identifier_namespace"))!=bool(v.get("identifier")):raise ValueError("Incomplete variant identifier")
    if item.get("effective_date") and t.parse_date(item["effective_date"])[0] is None:raise ValueError("Invalid effective date")
    for f in ("accessed_date","publication_date"):
        if item.get(f) and t.parse_date(item[f])[1]!="day":raise ValueError(f"Invalid {f}")

def import_evidence(db,path):
    items=json.loads(Path(path).read_text(encoding="utf-8"));stage(db);count=0
    with db:
        for item in items:
            validate_evidence(item)
            rid=target_id(item["revision"],item["row_number"])
            record=db.execute("SELECT * FROM release_candidate WHERE id=?",(rid,)).fetchone()
            if not record or record["title"]!=item["game"]:raise ValueError("Source row identity mismatch")
            v=item["variant"]
            vid="variant:"+t.digest(t.compact([rid,v]).encode())[:24]
            db.execute("INSERT OR IGNORE INTO release_variant(id,release_id,name,platform,edition,store,region,identifier_namespace,identifier) VALUES(?,?,?,?,?,?,?,?,?)",
                (vid,rid,v["name"],v["platform"],v["edition"],v["store"],v["region"],v.get("identifier_namespace"),v.get("identifier")))
            eid=t.digest(t.compact({k:item.get(k) for k in ("title","url","publisher","kind","publication_date","accessed_date")}).encode())[:24]
            db.execute("INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?,?)",(eid,item["title"],item["url"],item["publisher"],item["kind"],item.get("publication_date"),item["accessed_date"]))
            oid=t.digest(t.compact(item).encode())[:24]
            date,precision=t.parse_date(item.get("effective_date") or "")
            count+=db.execute("INSERT OR IGNORE INTO observation VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (oid,rid,item["dimension"],item["value"],item["scope"],date,precision,eid,item["rationale"],item["verification"],t.now())).rowcount
            db.execute("INSERT OR IGNORE INTO observation_variant VALUES(?,?)",(oid,vid))
    return {"inserted":count,"input_observations":len(items)}

def decide(db,rid,run,qid,decision,url,reason):
    if decision not in ("confirmed","rejected") or not t.safe_link(url) or not url.startswith(("https://","http://")) or not reason.strip():raise ValueError("Evidence URL and rationale required")
    c=db.execute("""SELECT 1 FROM release_candidate r JOIN enrichment_run e ON e.revision=r.revision
                    JOIN enrichment_candidate c ON c.run_id=e.id AND c.title=r.title
                    WHERE r.id=? AND e.id=? AND c.qid=?""",(rid,run,qid)).fetchone()
    if not c:raise ValueError("Not a candidate for this release profile")
    if decision=="confirmed" and db.execute("""SELECT 1 FROM (SELECT *,row_number() OVER(PARTITION BY release_id,qid ORDER BY id DESC) n FROM identity_decision)
          WHERE n=1 AND release_id=? AND decision='confirmed' AND qid<>?""",(rid,qid)).fetchone():
        raise ValueError("Reject the other confirmed QID first")
    with db:db.execute("INSERT INTO identity_decision(release_id,run_id,qid,decision,evidence_url,rationale,decided_at) VALUES(?,?,?,?,?,?,?)",(rid,run,qid,decision,url,reason,t.now()))

def export(db,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    t.export(db,out);snap=t.latest(db);rev=snap["revision"];report_data=report(db)
    run=db.execute("SELECT * FROM enrichment_run WHERE revision=? ORDER BY id DESC LIMIT 1",(rev,)).fetchone()
    base=json.loads((out/"records.json").read_text(encoding="utf-8"));by_row={r["source_row"]:r for r in base["records"]}
    profiles=[];queue=[];observations=[]
    for r in db.execute("SELECT * FROM release_candidate WHERE revision=? ORDER BY row_number",(rev,)):
        rid=r["id"];source=by_row[r["row_number"]]
        hints=[dict(x) for x in db.execute("SELECT namespace,identifier,evidence_url FROM identifier_hint WHERE release_id=? ORDER BY namespace,identifier",(rid,))]
        obs=[dict(x) for x in db.execute("""SELECT o.id,o.dimension,o.value,o.scope,o.effective_date,o.date_precision,o.rationale,o.verification,
              e.title evidence_title,e.url evidence_url,e.publisher evidence_publisher,e.kind evidence_kind,e.publication_date,e.accessed_date,ov.variant_id
              FROM observation o JOIN evidence e ON e.id=o.evidence_id JOIN observation_variant ov ON ov.observation_id=o.id WHERE o.release_id=? AND o.verification LIKE 'reviewed_%' ORDER BY o.dimension,o.effective_date""",(rid,))]
        decision=db.execute("SELECT * FROM (SELECT *,row_number() OVER(PARTITION BY release_id,qid ORDER BY id DESC) n FROM identity_decision) WHERE release_id=? AND n=1 AND decision='confirmed' ORDER BY id DESC LIMIT 1",(rid,)).fetchone()
        identity={**dict(decision),"review_scope":"base_game_entity_not_edition"} if decision and decision["decision"]=="confirmed" else None
        variants_list=[dict(v) for v in db.execute("SELECT * FROM release_variant WHERE release_id=? ORDER BY name",(rid,))]
        profile={"release_id":rid,"source_record_id":source["record_id"],"title":r["title"],"platform":r["platform"],"edition":r["edition"],"region":r["region"],"store":r["store"],
                 "scope_status":r["scope_status"],"source_state":source["source_state"],"source_url":source["source_url"],
                 "identifier_hints":hints,"confirmed_identity":identity,"variants":variants_list,"observations":obs,
                 "dimensions":{d:"unknown" for d in DIMENSIONS},
                 "note":"Provisional PC platform profile; observations are scoped dated claims, not a current full-release assessment."}
        profiles.append(profile)
        observations.extend({"release_id":rid,"title":r["title"],**o} for o in obs)
        if run and db.execute("SELECT 1 FROM enrichment_attempt WHERE run_id=? AND title=?",(run["id"],r["title"])).fetchone():
            candidates=[];row=db.execute("SELECT * FROM source_record WHERE revision=? AND row_number=?",(rev,r["row_number"])).fetchone()
            for c in db.execute("SELECT * FROM enrichment_candidate WHERE run_id=? AND title=?",(run["id"],r["title"])):
                md=json.loads(c["metadata_json"]);methods=json.loads(c["methods_json"]);score,signals=candidate_score(md,methods,row,[(h["namespace"],h["identifier"]) for h in hints])
                candidates.append({"qid":c["qid"],"url":"https://www.wikidata.org/wiki/"+c["qid"],"methods":methods,"metadata":md,"triage_score":score,"signals":signals})
            candidates.sort(key=lambda c:(-c["triage_score"],c["qid"]))
            queue.append({"release_id":rid,"title":r["title"],"source_row":r["row_number"],"source_release_date":source["release_date_raw"],"publisher":source["publisher_reported"],"source_url":source["source_url"],
                          "candidates":candidates,"candidate_count":len(candidates),"review_status":("confirmed" if identity else "pending"),"confirmed_identity":identity})
    manifest={**base["manifest"],"version":"0.2","scope":"provisional PC profiles, never inferred complete editions","evidence_policy":"Independent summaries of public documents; dated and scoped; no third-party text or artwork reproduced. No current playability inferred.","wikidata_metadata":"CC0; unconfirmed candidates in separate review export."}
    for name,obj in [("profiles.json",{"manifest":manifest,"profiles":profiles}),("evidence.json",{"manifest":manifest,"observations":observations}),("enrichment_queue.json",{"manifest":manifest,"run_id":run["id"] if run else None,"rows":queue}),("v02_stats.json",report_data)]:
        (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    fields=["release_id","title","source_release_date","publisher","candidate_count","top_qid","top_score","candidate_qids","candidate_urls","review_status","source_url"]
    with (out/"enrichment_queue.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in queue:
            cs=row["candidates"];top=cs[0] if cs else {}
            data={k:row[k] for k in fields if k in row};data.update(top_qid=top.get("qid",""),top_score=top.get("triage_score",""),candidate_qids=" | ".join(c["qid"] for c in cs),candidate_urls=" | ".join(c["url"] for c in cs))
            w.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")) else v) for k,v in data.items()})
    return {"profiles":len(profiles),"observations":len(observations),"review_queue_rows":len(queue)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--db",type=Path,default=BASE/"data/tracker.sqlite")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("stage");sub.add_parser("stats")
    a=sub.add_parser("match");a.add_argument("--contact",required=True);a.add_argument("--count",type=int,default=100)
    a=sub.add_parser("import-evidence");a.add_argument("--file",type=Path,default=BASE/"evidence-seed.json")
    a=sub.add_parser("export");a.add_argument("--out",type=Path,default=BASE/"export")
    a=sub.add_parser("decide");a.add_argument("--release-id",required=True);a.add_argument("--run",type=int,required=True);a.add_argument("--qid",required=True);a.add_argument("--decision",choices=("confirmed","rejected"),required=True);a.add_argument("--evidence",required=True);a.add_argument("--reason",required=True)
    args=p.parse_args();db=db_open(args.db)
    try:
        if args.cmd=="stage":r=stage(db)
        elif args.cmd=="stats":r=report(db)
        elif args.cmd=="match":r=run_match(db,args.contact,args.count)
        elif args.cmd=="import-evidence":r=import_evidence(db,args.file)
        elif args.cmd=="export":r=export(db,args.out)
        elif args.cmd=="decide":decide(db,args.release_id,args.run,args.qid,args.decision,args.evidence,args.reason);r={"saved":True}
        print(json.dumps(r,ensure_ascii=False,indent=2))
    finally:db.close()
if __name__=="__main__":main()
