"""Generate self-contained, read-only HTML dataset browser; no network or frameworks."""
from pathlib import Path
import base64
import hashlib
import re
import argparse,json
BASE=Path(__file__).parent
TEMPLATE=r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Game Preservation Observatory — Dataset preview</title>
<style>
:root{color-scheme:dark;--bg:#101413;--panel:#19201e;--line:#36403d;--ink:#f2f1e8;--muted:#a9b5ae;--accent:#b9ed91;--risk:#ffd17c;--dead:#ff9892;--fan:#96d8cc;--dev:#b9ed91}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1180px;margin:auto;padding:30px 24px 60px}a{color:var(--accent);text-underline-offset:3px}header{border-bottom:1px solid var(--line);padding-bottom:28px;display:flex;justify-content:space-between;align-items:end;gap:24px}h1{font-size:clamp(2rem,4vw,3.8rem);line-height:1.04;letter-spacing:-.06em;max-width:740px;margin:6px 0 12px;font-weight:650}h2{font-size:1.45rem;letter-spacing:-.03em;margin:0}p{margin:0}header p,.sub,.meta{color:var(--muted)}.stamp{font-size:12px;white-space:nowrap;color:var(--muted);padding:10px 0}.eyebrow{font-size:12px;font-weight:650;color:var(--accent);letter-spacing:.1em;text-transform:uppercase}.summary{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:24px 0 18px}.metric{border:1px solid var(--line);border-radius:8px;padding:14px;background:var(--panel)}.metric button{border:0;background:none;color:inherit;width:100%;text-align:left;padding:0;cursor:pointer}.metric strong{display:block;font-size:30px;line-height:1.1;letter-spacing:-.04em;font-variant-numeric:tabular-nums}.metric span{display:block;font-size:12px;margin-top:8px;color:var(--muted)}.notice{border-left:3px solid var(--risk);background:#29271e;padding:12px 15px;color:#e5debf;margin:0 0 26px;border-radius:0 6px 6px 0;font-size:13px}.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:15px 0 12px}.field{display:flex;flex-direction:column;gap:6px;min-width:155px}.field.search{flex:1;min-width:220px}label{font-size:12px;color:var(--muted)}input,select,button{font:inherit}input,select{width:100%;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:11px 12px;min-height:44px}button{cursor:pointer}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:3px}.reset,.page-btn{background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:10px 15px;min-height:44px}.page-btn:disabled{opacity:.35;cursor:not-allowed}.results-count{color:var(--muted);font-size:13px;margin:10px 0}.result{border-bottom:1px solid var(--line)}.result:first-child{border-top:1px solid var(--line)}summary{list-style:none;display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr) 135px 95px 20px;align-items:center;gap:14px;padding:16px 8px;cursor:pointer}summary::-webkit-details-marker{display:none}summary:hover{background:#1b2220}summary .name{font-weight:620;font-size:16px;overflow-wrap:anywhere}summary .publisher,summary .date{font-size:13px;color:var(--muted);overflow-wrap:anywhere}.state{display:inline-flex;align-items:center;gap:7px;font-size:12px;font-weight:650;line-height:1.3}.state::before{content:"";width:8px;height:8px;flex-shrink:0;border-radius:50%;background:currentColor}.At-Risk{color:var(--risk)}.Dead{color:var(--dead)}.Fan-Preserved,.Fan-Resurrected{color:var(--fan)}.Dev-Preserved{color:var(--dev)}.chev{color:var(--muted);font-size:20px;line-height:1}details[open] .chev{transform:rotate(90deg)}.details{padding:10px 12px 22px;display:grid;grid-template-columns:1fr 1fr;gap:16px;background:var(--panel);border-radius:6px;margin-bottom:12px}.detail label{display:block;color:var(--muted);font-size:12px;margin-bottom:3px}.detail p{overflow-wrap:anywhere}.detail.full{grid-column:1/-1}.detail .meta{font-size:12px}.pager{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-top:18px}.empty{padding:30px;text-align:center;color:var(--muted)}footer{margin-top:34px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}footer p+p{margin-top:7px}@media(max-width:740px){main{padding:24px 16px 40px}header{display:block}.stamp{margin-top:12px}.summary{grid-template-columns:repeat(2,minmax(0,1fr))}.metric:last-child{grid-column:1/-1}summary{grid-template-columns:minmax(0,1fr) auto 14px;gap:10px}.publisher,.date{display:none}.details{grid-template-columns:1fr}.field{flex:1}.field.search{min-width:100%}.reset{width:100%}.state{max-width:125px}}@media(prefers-reduced-motion:no-preference){summary{transition:background .15s}} 

.evidence-strip{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:0 0 24px;padding:14px 16px;border:1px solid var(--line);border-radius:8px;background:var(--panel)}.evidence-strip strong{color:var(--accent);font-variant-numeric:tabular-nums}.evidence-strip p{font-size:13px;color:var(--muted)}.ev-block{grid-column:1/-1;border-top:1px solid var(--line);padding-top:16px;display:grid;gap:10px}.ev-card{border:1px solid var(--line);background:var(--bg);border-radius:8px;padding:13px}.ev-card h3{margin:0 0 4px;font-size:15px}.ev-card p{margin:5px 0;font-size:13px;overflow-wrap:anywhere}.ev-card .evidence-meta{color:var(--muted);font-size:12px}.ev-mark{display:block;color:var(--accent);font-weight:550;font-size:11px;margin-top:3px}.ev-card a{font-size:12px}.detail label{font-weight:500}
</style></head><body><main>
<header><div><div class="eyebrow">Game preservation</div><h1>Preservation Observatory</h1><p>Browse reported risks, shutdowns and community restorations.</p></div><div class="stamp" id="stamp"></div></header>
<section class="summary" id="summary" aria-label="Source state counts"></section>
<div class="notice"><strong>Source-reported dataset, not a verified assessment.</strong> Entries may span platforms, regions or game modes. The reported state does not establish whether the PC edition currently works.</div>
<section class="evidence-strip" aria-label="Documentary evidence coverage"><strong id="evidence-count"></strong><p>Documentary observations concern named releases or features. They are not hands-on tests.</p></section>
<section aria-label="Browse records"><h2>PC-related records</h2><div class="toolbar">
<div class="field search"><label for="search">Search titles, publishers or notes</label><input id="search" type="search" placeholder="Search the dataset…"></div>
<div class="field"><label for="state">Reported state</label><select id="state"><option value="">All states</option></select></div>
<div class="field"><label for="evidence-filter">Evidence</label><select id="evidence-filter"><option value="">All records</option><option value="yes">Documented evidence</option><option value="no">No reviewed evidence</option></select></div><div class="field"><label for="sort">Sort</label><select id="sort"><option value="title">Title A–Z</option><option value="release">Release date (newest)</option><option value="shutdown">Shutdown date (newest)</option></select></div><button class="reset" id="reset">Reset</button></div>
<p class="results-count" id="count" aria-live="polite"></p><div id="results"></div>
<nav class="pager" aria-label="Results pages"><button class="page-btn" id="prev">Previous</button><span class="meta" id="page"></span><button class="page-btn" id="next">Next</button></nav>
</section>
<footer><p>Adapted from <a id="source" href="#">Stop Killing Games Wiki — Dead game list</a> by its contributors. <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. <a href="https://stopkillinggames.wiki.gg/wiki/Dead_game_list?action=history">Contributor history</a>.</p><p>Changes: PC/Windows filtering, whitespace/date normalization and provenance fields. Independent evidence summaries are separately attributed in each entry. This offline preview does not fetch live data. See the accompanying manifest for details.</p></footer>
</main><script id="dataset" type="application/json">__DATA__</script>
<script>
"use strict";
const data=JSON.parse(document.getElementById("dataset").textContent), records=data.records, manifest=data.manifest;
const profiles=new Map((data.profiles||[]).map(p=>[p.source_record_id,p]));
const documented=[...profiles.values()].filter(p=>p.observations.length);
const names={commercial_availability:"Commercial availability",official_service:"Official service",offline_play:"Offline play",authentication:"Authentication",community_restoration:"Community restoration",developer_preservation:"Developer preservation",source_code:"Source code"};
const values={delisting_announced:"Delisting announced",delisted_reported:"Delisted (reported)",available_reported:"Availability reported",shutdown_announced:"Shutdown announced",retired_reported:"Retirement documented",online_required_reported:"Online dependency documented",offline_mode_released:"Offline mode released",offline_mode_announced:"Offline mode announced",release_announced:"Restoration release announced",project_operational_reported:"Project reports operation",private_server_edition_released:"Private server edition released",online_account_required_reported:"Account requirement reported"};
const states=["At Risk","Dead","Fan-Resurrected","Fan-Preserved","Dev-Preserved"];
const $=id=>document.getElementById(id);
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function safeHref(node,url){try{if(typeof url!=="string"||!/^https?:\/\/[^/?#\s]+/.test(url)||/[\s\x00-\x1f\x7f\\]/.test(url)||url.split("://")[1]?.split(/[/?#]/)[0].includes("@")||url.length>4096)return;const u=new URL(url);if(["https:","http:"].includes(u.protocol)&&!u.username&&!u.password){node.href=u.href;node.rel="noopener noreferrer";}}catch{}}
function detail(label,value,full=false){const n=el("div","detail"+(full?" full":""));n.append(el("label",null,label),el("p",null,value||"Unknown / not recorded"));return n;}
const fmt=s=>s||"Unknown";
$("stamp").textContent="Source revision "+manifest.generated_from.revision+" · "+records.length+" records";
safeHref($("source"),manifest.source_url);
$("evidence-count").textContent=documented.length+" records with documentary evidence · "+documented.reduce((n,p)=>n+p.observations.length,0)+" observations";
for(const s of states){const opt=el("option",null,s);opt.value=s;$("state").append(opt);
 const m=el("div","metric");const b=el("button");b.type="button";b.setAttribute("aria-label","Filter "+s);b.append(el("strong",s.replaceAll(" ","-"),String(records.filter(r=>r.source_state===s).length)),el("span",null,s));b.onclick=()=>{$("state").value=s;page=0;render()};m.append(b);$("summary").append(m);}
let page=0;const pageSize=25;
function render(){
 const q=$("search").value.trim().toLocaleLowerCase(),state=$("state").value,sort=$("sort").value;
 const ef=$("evidence-filter").value;
 const filtered=records.filter(r=>{const has=Boolean(profiles.get(r.record_id)?.observations.length);return (!state||r.source_state===state)&&(!ef||(ef==="yes"?has:!has))&&(!q||[r.title,r.publisher_reported,r.platforms_reported,r.source_notes].join(" ").toLocaleLowerCase().includes(q))});
 filtered.sort((a,b)=>{if(sort!=="title"){const key=sort+"_date";const av=a[key]||"",bv=b[key]||"";if(av!==bv)return bv.localeCompare(av)}return a.title.localeCompare(b.title)||a.source_row-b.source_row});
 const pages=Math.max(1,Math.ceil(filtered.length/pageSize));page=Math.min(page,pages-1);
 $("count").textContent=filtered.length.toLocaleString()+" matching source records"+(state?" · "+state:"");
 $("page").textContent="Page "+(page+1)+" of "+pages;$("prev").disabled=page===0;$("next").disabled=page>=pages-1;
 const out=$("results");out.replaceChildren();if(!filtered.length){out.append(el("div","empty","No matching records."));return;}
 for(const r of filtered.slice(page*pageSize,(page+1)*pageSize)){
  const row=el("details","result"), summary=el("summary");
  const profile=profiles.get(r.record_id), name=el("span","name",r.title);
  if(profile?.observations.length)name.append(el("span","ev-mark",profile.observations.length+" documented observation"+(profile.observations.length===1?"":"s")));
  summary.append(name,el("span","publisher",fmt(r.publisher_reported)),el("span","state "+r.source_state.replaceAll(" ","-"),r.source_state),el("span","date",fmt(r.release_date)),el("span","chev","›"));row.append(summary);
  const d=el("div","details");d.append(detail("Reported publisher",r.publisher_reported),detail("Reported platforms",r.platforms_reported),
   detail("Reported release date",r.release_date_raw),detail("Reported shutdown date",r.shutdown_date_raw),
   detail("Single-player risk reported by source",r.single_player_risk_reported),detail("Subscription reported by source",r.subscription_reported),
   detail("Verified PC playability","Unknown — not independently tested"),detail("Verified commercial availability","Unknown — not independently tested"),
   detail("Source notes",r.source_notes,true));
  const section=el("section","ev-block");section.append(el("h2",null,"Documentary evidence"));
  if(!profile?.observations.length)section.append(el("p","meta","No independently reviewed document has been added for this record."));
  else for(const o of profile.observations){
   const variant=(profile.variants||[]).find(v=>v.id===o.variant_id);
   const item=el("article","ev-card");item.append(el("h3",null,(names[o.dimension]||o.dimension)+" · "+(values[o.value]||o.value)),el("p","evidence-meta",(variant?.name||"PC scope")+" · "+o.scope),el("p",null,o.rationale),el("p","evidence-meta","Effective date: "+(o.effective_date||"not stated")+" · "+o.evidence_publisher+" · reviewed "+o.accessed_date));
   const link=el("a",null,o.evidence_title);safeHref(link,o.evidence_url);item.append(link);section.append(item);
  }
  if(profile?.confirmed_identity){const item=el("article","ev-card");item.append(el("h3",null,"Reviewed game identity"),el("p",null,profile.confirmed_identity.qid+" · Base game, not edition verification"));const a=el("a",null,"Wikidata entity");safeHref(a,"https://www.wikidata.org/wiki/"+profile.confirmed_identity.qid);item.append(a);section.append(item)}
  d.append(section);
  const evidence=el("div","detail full");evidence.append(el("label",null,"Provenance"));const a=el("a",null,"Source revision "+r.source_revision+" · row "+r.source_row);safeHref(a,r.source_url);evidence.append(a,el("p","meta","CC BY-SA 4.0 · Source reported / unverified"));d.append(evidence);row.append(d);out.append(row);
 }
}
for(const id of ["search","state","sort","evidence-filter"]){$(id).addEventListener(id==="search"?"input":"change",()=>{page=0;render()})}
$("reset").onclick=()=>{$("search").value="";$("state").value="";$("sort").value="title";$("evidence-filter").value="";page=0;render()};
$("prev").onclick=()=>{page--;render()};$("next").onclick=()=>{page++;render()};
render();
</script></body></html>"""
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--records",type=Path,default=BASE/"export"/"records.json")
    p.add_argument("--output",type=Path,default=BASE/"preview.html")
    args=p.parse_args()
    data=json.loads(args.records.read_text(encoding="utf-8"))
    profiles=args.records.parent/"profiles.json"
    if profiles.exists():
        p=json.loads(profiles.read_text(encoding="utf-8"))
        if p["manifest"]["generated_from"]["revision"]!=data["manifest"]["generated_from"]["revision"]:
            raise ValueError("Profiles and records revisions disagree")
        data["profiles"]=p["profiles"]
    # Escaping '<' prevents arbitrary source text from closing the JSON script tag.
    encoded=json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    content=TEMPLATE.replace("__DATA__",encoded)
    script=re.search(r"<script>(.*?)</script>", TEMPLATE, re.S).group(1)
    style=re.search(r"<style>(.*?)</style>", TEMPLATE, re.S).group(1)
    token=lambda text: base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
    csp=f"default-src 'none'; script-src 'sha256-{token(script)}'; style-src 'sha256-{token(style)}'; base-uri 'none'; form-action 'none'; object-src 'none'"
    content=content.replace("<head>", f'<head><meta http-equiv="Content-Security-Policy" content="{csp}">',1)
    args.output.write_text(content,encoding="utf-8")
    print(f"Preview built for {len(data['records'])} PC-related rows: {args.output}")
if __name__=="__main__":main()
