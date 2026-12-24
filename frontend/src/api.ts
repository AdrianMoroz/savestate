export const STATES = ["At Risk","Dead","Fan-Resurrected","Fan-Preserved","Dev-Preserved"] as const;
export type PreservationState = typeof STATES[number];
export type Stats = {
  publication_id:string;source_revision:number;record_count:number;source_states:Record<PreservationState,number>;
  profiles_with_evidence:number;documentary_observations:number;hands_on_observations:number;documented_variants:number;
  confirmed_base_game_identities:number;license:string;
};
export type Summary = {record_id:string;title:string;publisher:string;platforms:string;source_state:PreservationState;release_date:string|null;shutdown_date:string|null;evidence_count:number;documented_variant_count:number;confirmed_base_game_identity:boolean};
export type SearchResult = {total:number;page:number;page_size:number;items:Summary[];publication_id:string};
export type Observation = {id:string;variant_id:string;dimension:string;value:string;scope:string;effective_date:string|null;rationale:string;verification:string;evidence_title:string;evidence_url:string;evidence_publisher:string;accessed_date:string;publication_date:string|null};
export type Variant = {id:string;name:string;edition:string;store:string;platform:string;region:string;identifier_namespace:string|null;identifier:string|null;scope_status:string};
export type Detail = {
 record:{record_id:string;title:string;publisher_reported:string;platforms_reported:string;source_state:PreservationState;release_date_raw:string;shutdown_date_raw:string;source_notes:string;source_url:string;retrieved_at:string;source_license:string;claim_status:string;single_player_risk_reported:string;subscription_reported:string};
 profile:{release_id:string;platform:string;edition:string;store:string;region:string;scope_status:string;confirmed_identity:{qid:string;review_scope:string;evidence_url:string;rationale:string}|null;variants:Variant[];observations:Observation[];dimensions:Record<string,string>;identifier_hints:{namespace:string;identifier:string;evidence_url:string}[]};
};
export type Filters = {q:string;state:string;evidence:string;sort:string;page:number};
export async function fetchJson<T>(path:string,signal?:AbortSignal):Promise<T>{
 const res=await fetch(path,{signal,headers:{Accept:"application/json"}});
 if(!res.ok) throw new Error(`Request failed (${res.status})`);
 return res.json() as Promise<T>;
}
export function search(filters:Filters,signal?:AbortSignal){
 const p=new URLSearchParams({q:filters.q,state:filters.state,evidence:filters.evidence,sort:filters.sort,page:String(filters.page),page_size:"20"});
 return fetchJson<SearchResult>("/api/v1/records?"+p,signal);
}
export function safeUrl(url:string):string|undefined{
 if(!/^https?:\/\/[^/?#\s]+/.test(url)||url.split("://")[1]?.split(/[/?#]/)[0].includes("@")||url.length>4096||/[\s\x00-\x1f\x7f\\]/.test(url))return undefined;
 try{const parsed=new URL(url);if(["https:","http:"].includes(parsed.protocol)&&!parsed.username&&!parsed.password)return parsed.href;}catch{/* invalid */}
 return undefined;
}
