use crate::catalog::{Catalog, Entry, STATES};
use axum::{
    Extension, Json, Router,
    body::Bytes,
    extract::{Path, Query, State},
    http::{HeaderValue, StatusCode, header},
    middleware,
    response::{IntoResponse, Response},
    routing::get,
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{path::PathBuf, sync::Arc};
use tower_http::{
    services::{ServeDir, ServeFile},
    set_header::SetResponseHeaderLayer,
    trace::TraceLayer,
};

#[derive(Clone)]
pub struct AppState {
    pub catalog: Arc<Catalog>,
    pub mode: &'static str,
}

#[derive(Debug, Deserialize)]
pub struct Filters {
    q: Option<String>,
    state: Option<String>,
    evidence: Option<String>,
    sort: Option<String>,
    page: Option<usize>,
    page_size: Option<usize>,
}

#[derive(Serialize)]
struct RecordSummary<'a> {
    record_id: &'a str,
    title: &'a str,
    publisher: &'a str,
    platforms: &'a str,
    source_state: &'a str,
    release_date: &'a Option<String>,
    shutdown_date: &'a Option<String>,
    evidence_count: usize,
    documented_variant_count: usize,
    confirmed_base_game_identity: bool,
}
impl<'a> From<&'a Entry> for RecordSummary<'a> {
    fn from(e: &'a Entry) -> Self {
        Self {
            record_id: &e.record.record_id,
            title: &e.record.title,
            publisher: &e.record.publisher_reported,
            platforms: &e.record.platforms_reported,
            source_state: &e.record.source_state,
            release_date: &e.record.release_date,
            shutdown_date: &e.record.shutdown_date,
            evidence_count: e.profile.observations.len(),
            documented_variant_count: e.profile.variants.len(),
            confirmed_base_game_identity: e.profile.confirmed_identity.is_some(),
        }
    }
}
fn error(status: StatusCode, message: &str) -> Response {
    (status, Json(json!({"error":message}))).into_response()
}
async fn health(State(s): State<AppState>) -> Json<Value> {
    Json(
        json!({"status":"ok","mode":s.mode,"source_revision":s.catalog.revision,"publication_id":s.catalog.id}),
    )
}
async fn stats(State(s): State<AppState>) -> Json<crate::catalog::Stats> {
    Json(s.catalog.stats())
}
async fn manifest(State(s): State<AppState>) -> Json<Value> {
    Json(
        json!({"publication_id":s.catalog.id,"source":s.catalog.manifest,"profile":s.catalog.profile_manifest,"mode":s.mode}),
    )
}
async fn records(State(s): State<AppState>, Query(f): Query<Filters>) -> Response {
    let q = f.q.unwrap_or_default().trim().to_lowercase();
    let state = f.state.unwrap_or_default();
    let evidence = f.evidence.unwrap_or_else(|| "all".into());
    let sort = f.sort.unwrap_or_else(|| "title".into());
    let page = f.page.unwrap_or(1);
    let size = f.page_size.unwrap_or(25);
    if q.chars().count() > 200
        || (!state.is_empty() && !STATES.contains(&state.as_str()))
        || !["all", "documented", "none"].contains(&evidence.as_str())
        || !["title", "release", "shutdown"].contains(&sort.as_str())
        || page == 0
        || size == 0
        || size > 100
        || page > 100_000
    {
        return error(
            StatusCode::BAD_REQUEST,
            "invalid search filters or pagination",
        );
    }
    let mut selected: Vec<&Entry> = s
        .catalog
        .entries
        .iter()
        .filter(|e| {
            (state.is_empty() || e.record.source_state == state)
                && (evidence == "all"
                    || (evidence == "documented" && !e.profile.observations.is_empty())
                    || (evidence == "none" && e.profile.observations.is_empty()))
                && (q.is_empty()
                    || [
                        &e.record.title,
                        &e.record.publisher_reported,
                        &e.record.platforms_reported,
                        &e.record.source_notes,
                    ]
                    .iter()
                    .any(|v| v.to_lowercase().contains(&q)))
        })
        .collect();
    selected.sort_by(|a, b| {
        let first = match sort.as_str() {
            "release" => b.record.release_date.cmp(&a.record.release_date),
            "shutdown" => b.record.shutdown_date.cmp(&a.record.shutdown_date),
            _ => std::cmp::Ordering::Equal,
        };
        first
            .then_with(|| {
                a.record
                    .title
                    .to_lowercase()
                    .cmp(&b.record.title.to_lowercase())
            })
            .then_with(|| a.record.source_row.cmp(&b.record.source_row))
    });
    let total = selected.len();
    let items: Vec<_> = selected
        .into_iter()
        .skip((page - 1) * size)
        .take(size)
        .map(RecordSummary::from)
        .collect();
    Json(json!({"publication_id":s.catalog.id,"total":total,"page":page,"page_size":size,"items":items})).into_response()
}
async fn record(State(s): State<AppState>, Path(id): Path<String>) -> Response {
    match s.catalog.get(&id) {
        Some(e) => Json(e).into_response(),
        None => error(StatusCode::NOT_FOUND, "record not found"),
    }
}
async fn download(Extension(data): Extension<Bytes>) -> Response {
    (
        [
            (
                header::CONTENT_DISPOSITION,
                "attachment; filename=preservation-catalog.json",
            ),
            (header::CONTENT_TYPE, "application/json"),
            (header::CACHE_CONTROL, "public, max-age=60"),
        ],
        data,
    )
        .into_response()
}
async fn api_missing() -> Response {
    error(StatusCode::NOT_FOUND, "API route not found")
}
pub fn router(state: AppState, frontend: Option<PathBuf>) -> Router {
    let public_records: Vec<_> = state.catalog.entries.iter().map(|e| &e.record).collect();
    let profiles: Vec<_> = state.catalog.entries.iter().map(|e| &e.profile).collect();
    let download_bytes = Bytes::from(serde_json::to_vec(&json!({"publication_id":state.catalog.id,"manifest":state.catalog.manifest,"profile_manifest":state.catalog.profile_manifest,"records":public_records,"profiles":profiles})).expect("validated catalogue is serializable"));
    let versioned = Router::new()
        .route("/stats", get(stats))
        .route("/manifest", get(manifest))
        .route("/records", get(records))
        .route("/records/{id}", get(record))
        .route("/download", get(download))
        .fallback(api_missing)
        .layer(Extension(download_bytes));
    let app = Router::new()
        .route("/healthz", get(health))
        .route("/readyz", get(health))
        .nest("/api/v1", versioned)
        .with_state(state);
    let app = if let Some(dir) = frontend {
        app.fallback_service(
            ServeDir::new(&dir).not_found_service(ServeFile::new(dir.join("index.html"))),
        )
    } else {
        app.fallback(api_missing)
    };
    app.layer(middleware::from_fn_with_state(crate::protection::Protection::default(), crate::protection::protect))
       .layer(SetResponseHeaderLayer::if_not_present(header::X_CONTENT_TYPE_OPTIONS,HeaderValue::from_static("nosniff")))
       .layer(SetResponseHeaderLayer::if_not_present(header::REFERRER_POLICY,HeaderValue::from_static("strict-origin-when-cross-origin")))
       .layer(SetResponseHeaderLayer::if_not_present(header::X_FRAME_OPTIONS,HeaderValue::from_static("DENY")))
       .layer(SetResponseHeaderLayer::if_not_present(header::CONTENT_SECURITY_POLICY,HeaderValue::from_static("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")))
       .layer(SetResponseHeaderLayer::if_not_present(header::HeaderName::from_static("permissions-policy"), HeaderValue::from_static("camera=(), microphone=(), geolocation=()")))
       .layer(TraceLayer::new_for_http().make_span_with(|r: &axum::extract::Request| tracing::info_span!("http_request", method=%r.method())))
}
