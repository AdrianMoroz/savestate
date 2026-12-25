use anyhow::{Context, Result, bail, ensure};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    fs,
    path::Path,
};

pub const STATES: [&str; 5] = [
    "At Risk",
    "Dead",
    "Fan-Resurrected",
    "Fan-Preserved",
    "Dev-Preserved",
];
const LICENSE: &str = "CC-BY-SA-4.0";
const MAX_ROWS: usize = 10_000;
const MAX_INPUT_BYTES: u64 = 16 * 1024 * 1024;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SourceRecord {
    pub record_id: String,
    pub source_revision: i64,
    pub source_row: i32,
    pub title: String,
    pub publisher_reported: String,
    pub platforms_reported: String,
    pub source_state: String,
    pub release_date: Option<String>,
    pub shutdown_date: Option<String>,
    pub source_notes: String,
    pub source_url: String,
    pub source_license: String,
    pub claim_status: String,
    #[serde(flatten)]
    pub other: BTreeMap<String, Value>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Variant {
    pub id: String,
    pub name: String,
    pub scope_status: String,
    #[serde(flatten)]
    pub other: BTreeMap<String, Value>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Observation {
    pub id: String,
    pub variant_id: String,
    pub dimension: String,
    pub value: String,
    pub scope: String,
    pub effective_date: Option<String>,
    pub rationale: String,
    pub verification: String,
    pub evidence_title: String,
    pub evidence_url: String,
    pub evidence_publisher: String,
    pub accessed_date: String,
    #[serde(flatten)]
    pub other: BTreeMap<String, Value>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Profile {
    pub release_id: String,
    pub source_record_id: String,
    pub title: String,
    pub platform: String,
    pub edition: String,
    pub region: String,
    pub store: String,
    pub scope_status: String,
    pub source_state: String,
    pub confirmed_identity: Option<Value>,
    pub variants: Vec<Variant>,
    pub observations: Vec<Observation>,
    pub dimensions: BTreeMap<String, String>,
    #[serde(flatten)]
    pub other: BTreeMap<String, Value>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Entry {
    pub record: SourceRecord,
    pub profile: Profile,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SourceExport {
    manifest: Value,
    records: Vec<SourceRecord>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ProfileExport {
    manifest: Value,
    profiles: Vec<Profile>,
}

#[derive(Clone, Debug)]
pub struct Catalog {
    pub id: String,
    pub revision: i64,
    pub manifest: Value,
    pub profile_manifest: Value,
    pub entries: Vec<Entry>,
    by_id: HashMap<String, usize>,
}
#[derive(Serialize, Debug, PartialEq)]
pub struct Stats {
    pub publication_id: String,
    pub source_revision: i64,
    pub record_count: usize,
    pub source_states: BTreeMap<String, usize>,
    pub profiles_with_evidence: usize,
    pub documentary_observations: usize,
    pub hands_on_observations: usize,
    pub documented_variants: usize,
    pub confirmed_base_game_identities: usize,
    pub license: &'static str,
}

fn revision(manifest: &Value) -> Result<i64> {
    let v = manifest
        .pointer("/generated_from/revision")
        .and_then(Value::as_i64)
        .context("missing manifest source revision")?;
    ensure!(v > 0, "source revision must be positive");
    ensure!(
        manifest["license"] == LICENSE,
        "unexpected manifest license"
    );
    Ok(v)
}
fn read_json<T: serde::de::DeserializeOwned>(path: &Path) -> Result<T> {
    ensure!(
        fs::metadata(path)?.len() <= MAX_INPUT_BYTES,
        "input exceeds size limit"
    );
    serde_json::from_slice(&fs::read(path)?).with_context(|| format!("parse {}", path.display()))
}
fn valid_url(s: &str) -> bool {
    if !s.starts_with("https://") && !s.starts_with("http://") {
        return false;
    }
    if s.len() > 4096
        || s.chars()
            .any(|c| c.is_whitespace() || c.is_control() || c == '\\')
    {
        return false;
    }
    // Reject empty authority before the WHATWG parser can repair malformed URLs.
    let authority = s
        .split_once("://")
        .unwrap()
        .1
        .split(['/', '?', '#'])
        .next()
        .unwrap_or("");
    !authority.is_empty()
        && !authority.contains('@')
        && url::Url::parse(s).is_ok_and(|u| {
            matches!(u.scheme(), "http" | "https")
                && u.host_str().is_some()
                && u.username().is_empty()
                && u.password().is_none()
        })
}
fn object_keys(v: &Value, required: &[&str], optional: &[&str]) -> Result<()> {
    let o = v.as_object().context("expected object")?;
    ensure!(
        required.iter().all(|k| o.contains_key(*k))
            && o.keys()
                .all(|k| required.contains(&k.as_str()) || optional.contains(&k.as_str())),
        "unexpected or missing public field"
    );
    Ok(())
}
fn string_fields(v: &Value, names: &[&str]) -> Result<()> {
    ensure!(
        names
            .iter()
            .all(|k| v[*k].as_str().is_some_and(|s| s.len() <= 16_384)),
        "invalid public string"
    );
    Ok(())
}
fn nullable_strings(v: &Value, names: &[&str]) -> Result<()> {
    ensure!(
        names
            .iter()
            .all(|k| v[*k].is_null() || v[*k].as_str().is_some_and(|s| s.len() <= 16_384)),
        "invalid optional string"
    );
    Ok(())
}
fn public_manifest(v: &Value, profile: bool) -> Result<()> {
    let required = [
        "title",
        "record_count",
        "source",
        "attribution",
        "source_url",
        "source_history",
        "license",
        "license_url",
        "changes",
        "generated_from",
        "wikidata_license",
        "warning",
    ];
    let extra = ["version", "scope", "evidence_policy", "wikidata_metadata"];
    object_keys(v, &required, if profile { &extra } else { &[] })?;
    string_fields(
        v,
        &[
            "title",
            "source",
            "attribution",
            "source_url",
            "source_history",
            "license",
            "license_url",
            "changes",
            "wikidata_license",
            "warning",
        ],
    )?;
    if profile {
        string_fields(v, &extra)?;
    }
    for k in ["source_url", "source_history", "license_url"] {
        ensure!(v[k].as_str().is_some_and(valid_url), "invalid manifest URL");
    }
    let g = &v["generated_from"];
    object_keys(
        g,
        &[
            "revision",
            "fetched_at",
            "sha256",
            "source_url",
            "license",
            "total",
            "pc_count",
        ],
        &[],
    )?;
    string_fields(g, &["fetched_at", "sha256", "source_url", "license"])?;
    ensure!(
        g["source_url"].as_str().is_some_and(valid_url)
            && g["license"] == LICENSE
            && g["total"].is_u64()
            && g["pc_count"].is_u64(),
        "invalid source manifest"
    );
    ensure!(
        g["sha256"]
            .as_str()
            .is_some_and(|s| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit())),
        "invalid source checksum"
    );
    Ok(())
}
fn validate_public_fields(e: &Entry) -> Result<()> {
    let r = serde_json::to_value(&e.record)?;
    let p = serde_json::to_value(&e.profile)?;
    object_keys(
        &r,
        &[
            "record_id",
            "source_revision",
            "source_row",
            "title",
            "publisher_reported",
            "platforms_reported",
            "source_state",
            "release_date",
            "shutdown_date",
            "source_notes",
            "source_url",
            "source_license",
            "claim_status",
            "commercial_availability",
            "homepage_reported",
            "official_pc_server_status",
            "pc_playability",
            "release_date_raw",
            "release_precision",
            "retrieved_at",
            "scope",
            "shutdown_date_raw",
            "shutdown_precision",
            "single_player_risk_reported",
            "source_links",
            "subscription_reported",
            "wikidata_identity",
        ],
        &[],
    )?;
    string_fields(
        &r,
        &[
            "record_id",
            "title",
            "publisher_reported",
            "platforms_reported",
            "source_state",
            "source_notes",
            "source_url",
            "source_license",
            "claim_status",
            "commercial_availability",
            "homepage_reported",
            "official_pc_server_status",
            "pc_playability",
            "release_date_raw",
            "retrieved_at",
            "scope",
            "shutdown_date_raw",
            "single_player_risk_reported",
            "subscription_reported",
        ],
    )?;
    nullable_strings(
        &r,
        &[
            "release_date",
            "shutdown_date",
            "release_precision",
            "shutdown_precision",
        ],
    )?;
    // The legacy base-match field is only allowed when it is a reviewed typed object.
    if !r["wikidata_identity"].is_null() {
        let v = &r["wikidata_identity"];
        object_keys(v, &["qid", "evidence_url", "note", "reviewed_at"], &[])?;
        string_fields(v, &["qid", "evidence_url", "note", "reviewed_at"])?;
        ensure!(
            v["qid"].as_str().is_some_and(valid_qid)
                && v["evidence_url"].as_str().is_some_and(valid_url),
            "invalid legacy identity"
        );
    }
    let links = r["source_links"]
        .as_array()
        .context("invalid source link list")?;
    ensure!(
        links.len() == 10
            && links.iter().all(|l| l.as_array().is_some_and(
                |l| l.len() <= 128 && l.iter().all(|v| v.as_str().is_some_and(valid_url))
            )),
        "invalid source links"
    );
    object_keys(
        &p,
        &[
            "release_id",
            "source_record_id",
            "title",
            "platform",
            "edition",
            "region",
            "store",
            "scope_status",
            "source_state",
            "source_url",
            "identifier_hints",
            "confirmed_identity",
            "variants",
            "observations",
            "dimensions",
            "note",
        ],
        &[],
    )?;
    string_fields(
        &p,
        &[
            "release_id",
            "source_record_id",
            "title",
            "platform",
            "edition",
            "region",
            "store",
            "scope_status",
            "source_state",
            "source_url",
            "note",
        ],
    )?;
    ensure!(
        p["source_url"].as_str().is_some_and(valid_url),
        "invalid profile source link"
    );
    let hints = p["identifier_hints"]
        .as_array()
        .context("invalid identifier hints")?;
    ensure!(hints.len() <= 128, "too many identifier hints");
    for h in hints {
        object_keys(h, &["evidence_url", "identifier", "namespace"], &[])?;
        string_fields(h, &["evidence_url", "identifier", "namespace"])?;
        ensure!(
            h["evidence_url"].as_str().is_some_and(valid_url)
                && ["steam", "gog"].contains(&h["namespace"].as_str().unwrap()),
            "invalid identifier hint"
        );
    }
    let i = &p["confirmed_identity"];
    if !i.is_null() {
        object_keys(
            i,
            &[
                "decided_at",
                "decision",
                "evidence_url",
                "id",
                "n",
                "qid",
                "rationale",
                "release_id",
                "review_scope",
                "run_id",
            ],
            &[],
        )?;
        string_fields(
            i,
            &[
                "decided_at",
                "decision",
                "evidence_url",
                "qid",
                "rationale",
                "release_id",
                "review_scope",
            ],
        )?;
        ensure!(
            i["id"].is_i64()
                && i["n"].is_i64()
                && i["run_id"].is_i64()
                && i["release_id"] == p["release_id"],
            "invalid identity scope"
        );
    }
    object_keys(
        &p["dimensions"],
        &[
            "commercial_availability",
            "official_service",
            "offline_play",
            "authentication",
            "community_restoration",
            "developer_preservation",
            "source_code",
        ],
        &[],
    )?;
    ensure!(
        e.profile.variants.len() <= 256 && e.profile.observations.len() <= 1024,
        "profile size limit"
    );
    for v in p["variants"].as_array().unwrap() {
        object_keys(
            v,
            &[
                "edition",
                "id",
                "identifier",
                "identifier_namespace",
                "name",
                "platform",
                "region",
                "release_id",
                "scope_status",
                "store",
            ],
            &[],
        )?;
        string_fields(
            v,
            &[
                "edition",
                "id",
                "name",
                "platform",
                "region",
                "release_id",
                "scope_status",
                "store",
            ],
        )?;
        nullable_strings(v, &["identifier", "identifier_namespace"])?;
        ensure!(v["release_id"] == p["release_id"], "invalid variant scope");
    }
    for o in p["observations"].as_array().unwrap() {
        object_keys(
            o,
            &[
                "accessed_date",
                "date_precision",
                "dimension",
                "effective_date",
                "evidence_kind",
                "evidence_publisher",
                "evidence_title",
                "evidence_url",
                "id",
                "publication_date",
                "rationale",
                "scope",
                "value",
                "variant_id",
                "verification",
            ],
            &[],
        )?;
        string_fields(
            o,
            &[
                "accessed_date",
                "dimension",
                "evidence_kind",
                "evidence_publisher",
                "evidence_title",
                "evidence_url",
                "id",
                "rationale",
                "scope",
                "value",
                "variant_id",
                "verification",
            ],
        )?;
        nullable_strings(o, &["date_precision", "effective_date", "publication_date"])?;
        ensure!(
            p["dimensions"]
                .get(o["dimension"].as_str().unwrap())
                .is_some(),
            "unknown evidence dimension"
        );
        ensure!(
            o["verification"] != "reviewed_hands_on" || o["evidence_kind"] == "independent_test",
            "invalid hands-on evidence"
        );
    }
    Ok(())
}
fn valid_qid(q: &str) -> bool {
    q.strip_prefix('Q')
        .is_some_and(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()))
}

fn sha256_hex(data: &[u8]) -> Result<String> {
    use std::fmt::Write as _;

    let digest = Sha256::digest(data);
    let mut hex = String::with_capacity(digest.len() * 2);
    for byte in digest.iter() {
        write!(&mut hex, "{byte:02x}")?;
    }
    Ok(hex)
}

impl Catalog {
    pub fn from_dir(dir: &Path) -> Result<Self> {
        let sources: SourceExport = read_json(&dir.join("records.json"))?;
        let profiles: ProfileExport = read_json(&dir.join("profiles.json"))?;
        let mut by_record = HashMap::new();
        for p in profiles.profiles {
            let key = p.source_record_id.clone();
            ensure!(by_record.insert(key, p).is_none(), "duplicate profile");
        }
        let mut entries = Vec::with_capacity(sources.records.len());
        for r in sources.records {
            let p = by_record
                .remove(&r.record_id)
                .context("record missing corresponding profile")?;
            entries.push(Entry {
                record: r,
                profile: p,
            });
        }
        ensure!(by_record.is_empty(), "orphan profiles");
        Self::new(sources.manifest, profiles.manifest, entries)
    }

    pub fn new(manifest: Value, profile_manifest: Value, mut entries: Vec<Entry>) -> Result<Self> {
        public_manifest(&manifest, false)?;
        public_manifest(&profile_manifest, true)?;
        let rev = revision(&manifest)?;
        let expected = format!("https://stopkillinggames.wiki.gg/wiki/Dead_game_list?oldid={rev}");
        for m in [&manifest, &profile_manifest] {
            ensure!(
                m["source_url"] == expected
                    && m["source_history"]
                        == "https://stopkillinggames.wiki.gg/wiki/Dead_game_list?action=history"
                    && m["license_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
                    && m["generated_from"]["source_url"]
                        == "https://stopkillinggames.wiki.gg/wiki/Dead_game_list",
                "unexpected upstream provenance URL"
            );
        }

        ensure!(
            revision(&profile_manifest)? == rev,
            "mixed source revisions"
        );
        ensure!(
            !entries.is_empty() && entries.len() <= MAX_ROWS,
            "invalid record count"
        );
        ensure!(
            manifest["record_count"].as_u64() == Some(entries.len() as u64),
            "manifest count mismatch"
        );
        ensure!(
            profile_manifest["record_count"].as_u64() == Some(entries.len() as u64),
            "profile manifest count mismatch"
        );
        let mut row_ids = HashSet::new();
        let mut record_ids = HashSet::new();
        let mut release_ids = HashSet::new();
        let mut observation_ids = HashSet::new();
        for e in &entries {
            validate_public_fields(e)?;
            ensure!(
                e.record.source_url == expected
                    && e.profile.other.get("source_url").and_then(Value::as_str)
                        == Some(expected.as_str()),
                "unexpected source record provenance URL"
            );
            let r = &e.record;
            let p = &e.profile;
            ensure!(
                r.source_revision == rev && r.source_row > 0,
                "invalid source row/revision"
            );
            ensure!(
                r.record_id == format!("skg:{rev}:{}", r.source_row),
                "source ID mismatch"
            );
            ensure!(
                row_ids.insert(r.source_row) && record_ids.insert(r.record_id.as_str()),
                "duplicate source record"
            );
            ensure!(
                r.source_license == LICENSE && r.claim_status == "source_reported_unverified",
                "invalid provenance status"
            );
            ensure!(
                STATES.contains(&r.source_state.as_str()) && !r.title.trim().is_empty(),
                "invalid state/title"
            );
            ensure!(valid_url(&r.source_url), "invalid source link");
            ensure!(
                r.other.get("pc_playability").and_then(Value::as_str) == Some("unknown")
                    && r.other
                        .get("commercial_availability")
                        .and_then(Value::as_str)
                        == Some("unknown")
                    && r.other
                        .get("official_pc_server_status")
                        .and_then(Value::as_str)
                        == Some("unknown"),
                "source row must not assert verified PC status"
            );
            ensure!(
                p.release_id == format!("pc:{rev}:{}", r.source_row)
                    && release_ids.insert(p.release_id.as_str()),
                "invalid profile ID"
            );
            ensure!(
                p.source_record_id == r.record_id
                    && p.title == r.title
                    && p.source_state == r.source_state,
                "profile/source mismatch"
            );
            ensure!(p.scope_status == "provisional", "unexpected profile scope");
            ensure!(
                p.dimensions.len() == 7 && p.dimensions.values().all(|s| s == "unknown"),
                "current status cannot be inferred"
            );
            if let Some(identity) = &p.confirmed_identity {
                ensure!(
                    identity["decision"] == "confirmed"
                        && identity["review_scope"] == "base_game_entity_not_edition",
                    "unreviewed or over-scoped identity"
                );
                ensure!(
                    identity["qid"].as_str().is_some_and(valid_qid),
                    "invalid Wikidata ID"
                );
                ensure!(
                    identity["evidence_url"].as_str().is_some_and(valid_url),
                    "invalid identity evidence URL"
                );
            }
            let mut variants = HashSet::new();
            for v in &p.variants {
                ensure!(
                    variants.insert(v.id.as_str())
                        && !v.name.trim().is_empty()
                        && v.scope_status == "documented_scope",
                    "invalid variant"
                );
            }
            for o in &p.observations {
                ensure!(
                    variants.contains(o.variant_id.as_str()),
                    "observation variant mismatch"
                );
                ensure!(
                    observation_ids.insert(o.id.as_str()),
                    "duplicate observation"
                );
                ensure!(
                    ["reviewed_documentary", "reviewed_hands_on"]
                        .contains(&o.verification.as_str()),
                    "pending evidence cannot be published"
                );
                ensure!(
                    valid_url(&o.evidence_url)
                        && !o.scope.trim().is_empty()
                        && !o.rationale.trim().is_empty(),
                    "missing evidence"
                );
            }
        }
        entries.sort_by_key(|e| e.record.source_row);
        let id = sha256_hex(&serde_json::to_vec(&(
            &manifest,
            &profile_manifest,
            &entries,
        ))?)?;
        let by_id = entries
            .iter()
            .enumerate()
            .map(|(i, e)| (e.record.record_id.clone(), i))
            .collect();
        Ok(Self {
            id,
            revision: rev,
            manifest,
            profile_manifest,
            entries,
            by_id,
        })
    }
    pub fn get(&self, id: &str) -> Option<&Entry> {
        self.by_id.get(id).map(|i| &self.entries[*i])
    }
    pub fn stats(&self) -> Stats {
        let mut states: BTreeMap<String, usize> =
            STATES.iter().map(|s| (s.to_string(), 0)).collect();
        let mut stats = Stats {
            publication_id: self.id.clone(),
            source_revision: self.revision,
            record_count: self.entries.len(),
            source_states: BTreeMap::new(),
            profiles_with_evidence: 0,
            documentary_observations: 0,
            hands_on_observations: 0,
            documented_variants: 0,
            confirmed_base_game_identities: 0,
            license: LICENSE,
        };
        for e in &self.entries {
            *states.entry(e.record.source_state.clone()).or_default() += 1;
            stats.profiles_with_evidence += usize::from(!e.profile.observations.is_empty());
            stats.documented_variants += e.profile.variants.len();
            stats.confirmed_base_game_identities +=
                usize::from(e.profile.confirmed_identity.is_some());
            for o in &e.profile.observations {
                match o.verification.as_str() {
                    "reviewed_documentary" => stats.documentary_observations += 1,
                    "reviewed_hands_on" => stats.hands_on_observations += 1,
                    _ => {}
                }
            }
        }
        stats.source_states = states;
        stats
    }
    pub fn validate_id(&self, expected: &str) -> Result<()> {
        if self.id != expected {
            bail!("stored catalog checksum mismatch");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::sha256_hex;

    #[test]
    fn sha256_hex_preserves_lowercase_and_zero_padding() {
        assert_eq!(
            sha256_hex(b"abc").unwrap(),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(
            sha256_hex(b"").unwrap(),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }
}
