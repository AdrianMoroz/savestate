use axum::{
    body::{Body, to_bytes},
    http::{Request, StatusCode},
};
use preservation_observatory::{
    api::{AppState, router},
    catalog::Catalog,
};
use serde_json::Value;
use std::{path::Path, sync::Arc};
use tower::ServiceExt;

fn catalog() -> Catalog {
    Catalog::from_dir(
        Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../dataset")
            .as_path(),
    )
    .unwrap()
}
fn app() -> axum::Router {
    router(
        AppState {
            catalog: Arc::new(catalog()),
            mode: "demo",
        },
        None,
    )
}
async fn get(uri: &str) -> (StatusCode, Value) {
    let res = app()
        .oneshot(Request::builder().uri(uri).body(Body::empty()).unwrap())
        .await
        .unwrap();
    let status = res.status();
    let body = to_bytes(res.into_body(), 16 * 1024 * 1024).await.unwrap();
    (status, serde_json::from_slice(&body).unwrap())
}
#[test]
fn baseline_integrity() {
    let c = catalog();
    let s = c.stats();
    assert_eq!(s.record_count, 845);
    assert_eq!(s.profiles_with_evidence, 7);
    assert_eq!(s.documentary_observations, 10);
    assert_eq!(s.documented_variants, 8);
    assert_eq!(s.confirmed_base_game_identities, 4);
    assert_eq!(s.hands_on_observations, 0);
    assert_eq!(c.id, catalog().id);
}
#[test]
fn reject_mixed_revision() {
    let mut c = catalog();
    c.profile_manifest["generated_from"]["revision"] = 123.into();
    assert!(Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err());
}
#[test]
fn reject_duplicate_records() {
    let mut c = catalog();
    c.entries.push(c.entries[0].clone());
    c.manifest["record_count"] = 846.into();
    c.profile_manifest["record_count"] = 846.into();
    assert!(Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err());
}
#[test]
fn reject_pending_observation() {
    let mut c = catalog();
    let r = c
        .entries
        .iter_mut()
        .find(|r| !r.profile.observations.is_empty())
        .unwrap();
    r.profile.observations[0].verification = "pending".into();
    assert!(Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err());
}
#[test]
fn reject_unreviewed_identity() {
    let mut c = catalog();
    let r = c
        .entries
        .iter_mut()
        .find(|r| r.profile.confirmed_identity.is_some())
        .unwrap();
    r.profile.confirmed_identity.as_mut().unwrap()["decision"] = "candidate".into();
    assert!(Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err());
}
#[test]
fn reject_false_current_status() {
    let mut c = catalog();
    c.entries[0]
        .profile
        .dimensions
        .insert("offline_play".into(), "playable".into());
    assert!(Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err());
}
#[tokio::test]
async fn health_and_stats() {
    let (status, v) = get("/healthz").await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(v["mode"], "demo");
    let (status, v) = get("/api/v1/stats").await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(v["record_count"], 845);
    assert_eq!(v["source_revision"], 969);
}
#[tokio::test]
async fn evidence_filter() {
    let (status, v) = get("/api/v1/records?evidence=documented").await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(v["total"], 7);
    assert_eq!(v["items"].as_array().unwrap().len(), 7);
    assert!(
        v["items"]
            .as_array()
            .unwrap()
            .iter()
            .all(|i| i["evidence_count"].as_u64().unwrap() > 0)
    );
}
#[tokio::test]
async fn state_filter_and_pagination() {
    let (_, a) = get("/api/v1/records?state=Dead&page=1&page_size=5").await;
    let (_, b) = get("/api/v1/records?state=Dead&page=2&page_size=5").await;
    assert_eq!(a["total"], 272);
    assert_eq!(a["items"].as_array().unwrap().len(), 5);
    assert_ne!(a["items"][0]["record_id"], b["items"][0]["record_id"]);
}
#[tokio::test]
async fn search_and_detail() {
    let (_, v) = get("/api/v1/records?q=The%20Crew%202").await;
    assert!(v["total"].as_u64().unwrap() > 0);
    let id = v["items"]
        .as_array()
        .unwrap()
        .iter()
        .find(|x| x["title"] == "The Crew 2")
        .unwrap()["record_id"]
        .as_str()
        .unwrap();
    let (status, r) = get(&format!("/api/v1/records/{id}")).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(r["profile"]["dimensions"]["offline_play"], "unknown");
    assert!(
        r["profile"]["observations"]
            .as_array()
            .unwrap()
            .iter()
            .any(|o| o["value"] == "offline_mode_released")
    );
}
#[tokio::test]
async fn invalid_limits_and_filters() {
    for uri in [
        "/api/v1/records?page=0",
        "/api/v1/records?page_size=101",
        "/api/v1/records?state=bogus",
        "/api/v1/records?sort=bogus",
        "/api/v1/records?evidence=bogus",
    ] {
        assert_eq!(get(uri).await.0, StatusCode::BAD_REQUEST);
    }
}
#[tokio::test]
async fn not_found() {
    assert_eq!(
        get("/api/v1/records/not-a-record").await.0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        get("/api/v1/private-review-queue").await.0,
        StatusCode::NOT_FOUND
    );
}
#[tokio::test]
async fn download_and_provenance() {
    let (status, v) = get("/api/v1/download").await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(v["records"].as_array().unwrap().len(), 845);
    assert_eq!(v["profiles"].as_array().unwrap().len(), 845);
    assert_eq!(v["manifest"]["license"], "CC-BY-SA-4.0");
    assert!(v.get("review_queue").is_none());
}
#[tokio::test]
async fn readonly() {
    let res = app()
        .oneshot(
            Request::builder()
                .method("POST")
                .uri("/api/v1/records")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(res.status(), StatusCode::METHOD_NOT_ALLOWED);
}

#[test]
fn rejects_unknown_fields_and_bad_url() {
    for case in 0..6 {
        let mut c = catalog();
        match case {
            0 => {
                c.entries[0]
                    .record
                    .other
                    .insert("internal_test_marker".into(), "hidden".into());
            }
            1 => {
                c.entries[0].record.source_url = "https:///not-a-host".into();
            }
            2 => {
                c.entries[0]
                    .profile
                    .other
                    .insert("internal_token".into(), "hidden".into());
            }
            3 => {
                c.manifest["internal_token"] = "hidden".into();
            }
            4 => {
                c.entries[0].record.source_url = "javascript:alert(1)".into();
            }
            _ => {
                c.entries[0].profile.other.insert("identifier_hints".into(), serde_json::json!([{"namespace":"steam","identifier":"1","evidence_url":"https://example.com","private":"test"}]));
            }
        }
        assert!(
            Catalog::new(c.manifest, c.profile_manifest, c.entries).is_err(),
            "case {case}"
        );
    }
}
#[tokio::test]
async fn hostile_inputs_are_inert() {
    let a = app();
    for (uri, expected) in [
        ("/api/v1/records?q=%27%20OR%201%3D1", 200),
        (
            "/api/v1/records?q=%3Cscript%3Ealert%281%29%3C%2Fscript%3E",
            200,
        ),
        ("/api/v1/records?sort=title%3BSELECT%201", 400),
        ("/api/v1/records/%3Csvg%20onload%3Dalert%281%29%3E", 404),
        ("/api/v1/private-review-queue", 404),
    ] {
        let r = a
            .clone()
            .oneshot(Request::builder().uri(uri).body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(r.status().as_u16(), expected);
        if expected == 200 {
            let body = to_bytes(r.into_body(), 1024 * 1024).await.unwrap();
            let v: Value = serde_json::from_slice(&body).unwrap();
            assert_eq!(v["total"], 0);
        }
    }
}
#[tokio::test]
async fn request_guards_and_headers() {
    let a = app();
    for (uri, body, expected) in [
        (
            format!("/api/v1/records?q={}", "a".repeat(4096)),
            false,
            414,
        ),
        ("/api/v1/records".to_string(), true, 400),
    ] {
        let mut req = Request::builder().uri(uri);
        if body {
            req = req.header("content-length", "1");
        }
        let r = a
            .clone()
            .oneshot(
                req.body(if body { Body::from("a") } else { Body::empty() })
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(r.status().as_u16(), expected);
        assert!(r.headers().contains_key("content-security-policy"));
    }
}
#[tokio::test]
async fn download_limit_and_cached_bytes() {
    let a = app();
    for _ in 0..8 {
        let r = a
            .clone()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/download")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(r.status(), 200);
        assert_eq!(r.headers()["content-type"], "application/json");
        assert_eq!(r.headers()["cache-control"], "public, max-age=60");
    }
    let r = a
        .clone()
        .oneshot(
            Request::builder()
                .uri("/api/v1/download")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(r.status(), 429);
    assert!(r.headers().contains_key("retry-after"));
    let r = a
        .oneshot(
            Request::builder()
                .uri("/healthz")
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert_eq!(r.status(), 200);
}
#[tokio::test]
async fn global_rate_limit_and_spoofed_ip_headers() {
    let a = app();
    let mut limited = false;
    for i in 0..500 {
        let r = a
            .clone()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/manifest")
                    .header("x-forwarded-for", format!("192.0.2.{}", i % 255))
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        if r.status() == 429 {
            limited = true;
            break;
        }
        assert_eq!(r.status(), 200);
    }
    assert!(limited, "spoofed headers must not evade process quota");
}
