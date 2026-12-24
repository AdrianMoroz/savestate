import {StrictMode,useEffect,useState,useRef,useMemo} from "react";
import {createRoot} from "react-dom/client";
import {STATES,fetchJson,search,safeUrl,type Stats,type Summary,type Detail,type Filters,type SearchResult,type PreservationState} from "./api";
import "./style.css";
const LABELS:Record<PreservationState,string>={"At Risk":"At risk","Dead":"Dead","Fan-Resurrected":"Fan-resurrected","Fan-Preserved":"Fan-preserved","Dev-Preserved":"Developer-preserved"};
const COLOR:Record<PreservationState,string>={"At Risk":"risk","Dead":"dead","Fan-Resurrected":"resurrected","Fan-Preserved":"fan","Dev-Preserved":"developer"};
const INITIAL:Filters={q:"",state:"",evidence:"all",sort:"title",page:1};
const fmt=(n:number)=>n.toLocaleString("en-US");
const label=(s:string)=>s.replaceAll("_"," ").replace(/^./, c=>c.toUpperCase());
const date=(s:string|null|undefined)=>s||"Not recorded";
function Status({state}:{state:PreservationState}){return <span className={"status "+COLOR[state]}><span className="dot"/>{LABELS[state]}</span>}
function External({href,children}:{href:string;children:React.ReactNode}){const safe=safeUrl(href);return safe?<a href={safe} target="_blank" rel="noopener noreferrer">{children}<span aria-hidden="true"> ↗</span></a>:<span>{children}</span>}
function App(){
 const [tab,setTab]=useState<"catalogue"|"methodology"|"data">("catalogue");
 const [stats,setStats]=useState<Stats|null>(null),[statsError,setStatsError]=useState("");
 const [filters,setFilters]=useState<Filters>(INITIAL),[query,setQuery]=useState("");
 const [data,setData]=useState<SearchResult|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState("");
 const [selected,setSelected]=useState<string|null>(null),[detail,setDetail]=useState<Detail|null>(null),[detailError,setDetailError]=useState("");
 const [reload,setReload]=useState(0);
 const dialog=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const c=new AbortController();setStatsError("");fetchJson<Stats>("/api/v1/stats",c.signal).then(setStats).catch(e=>{if(!c.signal.aborted)setStatsError(String(e.message||e))});return()=>c.abort()},[reload]);
 useEffect(()=>{const t=window.setTimeout(()=>setFilters(x=>({...x,q:query,page:1})),250);return()=>window.clearTimeout(t)},[query]);
 useEffect(()=>{const c=new AbortController();setLoading(true);setError("");search(filters,c.signal).then(r=>{if(!c.signal.aborted){setData(r);setLoading(false)}}).catch(e=>{if(!c.signal.aborted){setError(String(e.message||e));setLoading(false)}});return()=>c.abort()},[filters,reload]);
 useEffect(()=>{if(!selected){dialog.current?.close();return}setDetail(null);setDetailError("");dialog.current?.showModal();const c=new AbortController();fetchJson<Detail>("/api/v1/records/"+encodeURIComponent(selected),c.signal).then(x=>{if(!c.signal.aborted)setDetail(x)}).catch(e=>{if(!c.signal.aborted)setDetailError(String(e.message||e))});return()=>c.abort()},[selected]);
 const pages=useMemo(()=>Math.max(1,Math.ceil((data?.total||0)/(data?.page_size||20))),[data]);
 const update=(patch:Partial<Filters>)=>setFilters(x=>({...x,...patch,page:patch.page??1}));
 const clear=()=>{setQuery("");setFilters(INITIAL)};
 function openRecord(r:Summary){if(selected===r.record_id)return;setSelected(r.record_id)}
 function filterState(s:string){setTab("catalogue");update({state:filters.state===s?"":s})}
 return <>
  <header className="top"><div className="top-inner"><button className="brand" onClick={()=>{setTab("catalogue");clear()}} aria-label="Game Preservation Observatory, home"><span className="mark"><span/><span/><span/></span><span>Game Preservation<br/><strong>Observatory</strong></span></button><nav aria-label="Primary navigation">{(["catalogue","methodology","data"] as const).map(x=><button key={x} className={tab===x?"active":""} aria-current={tab===x?"page":undefined} onClick={()=>setTab(x)}>{x==="data"?"Open data":label(x)}</button>)}</nav><div className="revision"><span className="live-dot"/>{stats?"Snapshot "+stats.source_revision:"Loading snapshot"}</div></div></header>
  <main>
   <div className="hero"><div><p className="eyebrow">VIDEO GAME PRESERVATION · OPEN DATA</p><h1>{tab==="catalogue"?"Track what survives.":tab==="methodology"?"Every claim needs a source.":"Explore the underlying data."}</h1><p className="lead">{tab==="catalogue"?"Explore reported risks, discontinued services and community efforts to preserve PC games.":tab==="methodology"?"Understand what our source records, documented evidence and identity reviews can—and cannot—establish.":"Download a reproducible snapshot of our public catalogue, evidence and release scopes."}</p></div><div className="hero-index"><strong>{stats?fmt(stats.record_count):"—"}</strong><span>PC-related source records</span></div></div>
   {statsError&&<div className="error" role="alert">Statistics unavailable. <button onClick={()=>setReload(x=>x+1)}>Retry</button></div>}
   {tab==="catalogue"&&<>
    <section className="metrics" aria-label="Reported state totals">{STATES.map(s=><button key={s} onClick={()=>filterState(s)} className={"metric "+COLOR[s]+(filters.state===s?" chosen":"")} aria-pressed={filters.state===s}><span className="metric-state"><span className="dot"/>{LABELS[s]}</span><strong>{stats?fmt(stats.source_states[s]):"—"}</strong><span className="small">source records</span></button>)}</section>
    <div className="evidence-banner"><div><strong>{stats?fmt(stats.profiles_with_evidence):"—"} records with reviewed documentary evidence</strong><span>{stats?fmt(stats.documentary_observations):"—"} documented observations · {stats?fmt(stats.hands_on_observations):"—"} hands-on tests</span></div><button onClick={()=>update({evidence:filters.evidence==="documented"?"all":"documented"})} aria-pressed={filters.evidence==="documented"}>{filters.evidence==="documented"?"Show all records":"Browse evidence"} <span aria-hidden="true">→</span></button></div>
    <section className="catalogue"><div className="section-head"><h2>Catalogue</h2><p>Preservation labels reflect source reports, not verified playability.</p></div>
     <div className="controls"> <label className="search-field"><span>Search catalogue</span><input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Title, publisher, platform or notes…" maxLength={200}/></label>
      <label><span>Reported state</span><select value={filters.state} onChange={e=>update({state:e.target.value})}><option value="">All states</option>{STATES.map(s=><option key={s} value={s}>{LABELS[s]}</option>)}</select></label>
      <label><span>Evidence</span><select value={filters.evidence} onChange={e=>update({evidence:e.target.value})}><option value="all">All records</option><option value="documented">Documented evidence</option><option value="none">No reviewed evidence</option></select></label>
      <label><span>Sort by</span><select value={filters.sort} onChange={e=>update({sort:e.target.value})}><option value="title">Title A–Z</option><option value="release">Release date</option><option value="shutdown">Shutdown date</option></select></label>
      <button className="reset" onClick={clear}>Reset</button>
     </div>
     <div className="results-meta" aria-live="polite">{loading?"Loading records…":error?"Couldn't load records":`${fmt(data?.total||0)} matching records`}</div>
     {error?<div className="error" role="alert">{error} <button onClick={()=>setReload(x=>x+1)}>Retry</button></div>:<div className="table-box" aria-busy={loading}>
      <div className="table-head"><span>Game / publisher</span><span>Reported state</span><span>Release</span><span>Evidence</span><span/></div>
      {!loading&&data?.items.length===0?<div className="empty">No records match these filters. <button onClick={clear}>Clear filters</button></div>:data?.items.map(r=><button className="record" key={r.record_id} onClick={()=>openRecord(r)}><div className="game-title"><strong>{r.title}</strong><small>{r.publisher||"Publisher unknown"}</small></div><Status state={r.source_state}/><span className="release">{date(r.release_date)}</span><span className={r.evidence_count?"documented":"no-evidence"}>{r.evidence_count?`${r.evidence_count} documented`:"Not reviewed"}</span><span className="arrow" aria-hidden="true">↗</span></button>)}
     </div>}
     <div className="pagination"><button disabled={loading||filters.page<=1} onClick={()=>update({page:filters.page-1})}>← Previous</button><span>Page {filters.page} of {pages}</span><button disabled={loading||filters.page>=pages} onClick={()=>update({page:filters.page+1})}>Next →</button></div>
    </section>
   </>}
   {tab==="methodology"&&<section className="info-panel"><h2>How to read this catalogue</h2><div className="info-grid">
    <article><h3>1. A source row</h3><p>The Stop Killing Games Wiki list is imported as a historical snapshot. A row can cover several platforms, an online feature or more than one release. Reported state is not a current PC playability claim.</p></article>
    <article><h3>2. Documented release scopes</h3><p>Separately reviewed publisher notices and restoration-project announcements are attached to a named platform or release scope, with evidence links and dates.</p></article>
    <article><h3>3. Identity review</h3><p>Wikidata candidates are generated automatically but remain private until reviewed. A confirmed game identity does not establish the identity of every edition or server.</p></article>
    <article><h3>4. Unknown is explicit</h3><p>We do not infer offline playability, acquisition, authentication or server operation from an old shutdown notice. No independent game testing has been performed in this dataset.</p></article>
   </div><p>Upstream classification and source authors: <External href="https://stopkillinggames.wiki.gg/wiki/Dead_game_list">Stop Killing Games Wiki</External>.</p></section>}
   {tab==="data"&&<section className="info-panel"><h2>Download the catalogue</h2><p className="body-copy">The public JSON export contains source records, provisional PC profiles, reviewed observations and attribution. It excludes the unconfirmed matching queue.</p><div className="download-card"><div><strong>Current snapshot · JSON</strong><p>{stats?fmt(stats.record_count)+" records · revision "+stats.source_revision:"Loading snapshot"}</p></div><a className="primary" href="/api/v1/download" download>Download JSON ↓</a></div><h3>REST API</h3><div className="endpoint-list">{[["/api/v1/stats","Catalogue statistics"],["/api/v1/records?page_size=10","Paginated search"],["/api/v1/manifest","Source provenance"]].map(([url,title])=><a href={url} key={url} target="_blank" rel="noopener"><span>{title}</span><code>{url}</code><span>↗</span></a>)}</div><p className="body-copy">Source adaptation: <External href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</External>. Wikidata structured metadata: CC0. See the accompanying manifest for attribution and changes.</p></section>}
  </main>
  <footer><div><strong>Game Preservation Observatory</strong><span>Open source · Evidence-first · v0.5</span></div><p>Adapted from <External href="https://stopkillinggames.wiki.gg/wiki/Dead_game_list">Stop Killing Games Wiki contributors</External> under <External href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</External>. <External href="https://stopkillinggames.wiki.gg/wiki/Dead_game_list?action=history">Contributor history</External>.</p></footer>
  <dialog ref={dialog} onClose={()=>setSelected(null)} onClick={e=>{if(e.target===dialog.current)dialog.current?.close()}}><div className="dialog-inner"><div className="dialog-top"><span>RECORD DETAIL</span><button onClick={()=>dialog.current?.close()} aria-label="Close record">×</button></div>{detailError?<p className="error">{detailError}</p>:detail?<RecordDetail detail={detail}/>:<p className="empty">Loading record…</p>}</div></dialog>
 </>;
}
function RecordDetail({detail}:{detail:Detail}){
 const {record:r,profile:p}=detail;
 return <><h2 className="detail-title">{r.title}</h2><div className="detail-sub"><Status state={r.source_state}/><span>{r.publisher_reported}</span></div><div className="source-warning">Source-reported classification · PC release profile remains provisional.</div><dl className="detail-facts"><div><dt>Reported platforms</dt><dd>{r.platforms_reported}</dd></div><div><dt>Release date</dt><dd>{date(r.release_date_raw)}</dd></div><div><dt>Shutdown date</dt><dd>{date(r.shutdown_date_raw)}</dd></div><div><dt>PC profile scope</dt><dd>{p.platform} · edition {p.edition}</dd></div></dl>
 <section className="details-section"><h3>Reviewed evidence ({p.observations.length})</h3>{p.observations.length===0?<p className="muted">No documentary observation has been reviewed for this record.</p>:p.observations.map(o=>{const variant=p.variants.find(v=>v.id===o.variant_id);return <article className="observation" key={o.id}><div className="observation-meta"><span>{label(o.dimension)}</span><span>{o.effective_date||"Date not stated"}</span></div><h4>{label(o.value)}</h4><p className="scope">{variant?.name||"PC scope"} · {o.scope}</p><p>{o.rationale}</p><p className="evidence-link"><External href={o.evidence_url}>{o.evidence_title}</External><br/><small>{o.evidence_publisher} · accessed {o.accessed_date} · {label(o.verification)}</small></p></article>})}</section>
 <section className="details-section"><h3>Current preservation assessment</h3><p className="muted">Dated observations do not establish current release-wide functionality.</p><dl className="dimensions">{Object.entries(p.dimensions).map(([k,v])=><div key={k}><dt>{label(k)}</dt><dd>{label(v)}</dd></div>)}</dl></section>
 {p.confirmed_identity&&<section className="details-section"><h3>Reviewed game identity</h3><p><External href={"https://www.wikidata.org/wiki/"+p.confirmed_identity.qid}>{p.confirmed_identity.qid}</External> · Base game, not edition verification.</p><p>{p.confirmed_identity.rationale}</p></section>}
 <section className="details-section"><h3>Source notes</h3><p>{r.source_notes||"No additional notes."}</p><p className="muted"><External href={r.source_url}>Original source revision</External> · {r.source_license}</p></section></>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><App/></StrictMode>);
