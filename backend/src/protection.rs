//! Process-wide limits. Client-IP rate limiting is handled by the trusted reverse proxy.
//! No request headers are trusted as client identity.
use axum::{
    body::Body,
    extract::{Request, State},
    http::{StatusCode, header},
    middleware::Next,
    response::{IntoResponse, Response},
};
use std::{
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tokio::sync::Semaphore;

struct Bucket {
    tokens: f64,
    last: Instant,
    capacity: f64,
    refill: f64,
}
impl Bucket {
    fn new(capacity: f64, refill: f64) -> Self {
        Self {
            tokens: capacity,
            last: Instant::now(),
            capacity,
            refill,
        }
    }
    fn take(&mut self) -> bool {
        let now = Instant::now();
        self.tokens = (self.tokens + now.duration_since(self.last).as_secs_f64() * self.refill)
            .min(self.capacity);
        self.last = now;
        if self.tokens >= 1.0 {
            self.tokens -= 1.0;
            true
        } else {
            false
        }
    }
}
#[derive(Clone)]
pub struct Protection {
    general: Arc<Mutex<Bucket>>,
    downloads: Arc<Mutex<Bucket>>,
    concurrent: Arc<Semaphore>,
}
impl Default for Protection {
    fn default() -> Self {
        // Conservative prototype limits; tune using real load measurements.
        Self {
            general: Arc::new(Mutex::new(Bucket::new(120., 60.))),
            downloads: Arc::new(Mutex::new(Bucket::new(8., 2.))),
            concurrent: Arc::new(Semaphore::new(24)),
        }
    }
}
fn limited() -> Response {
    (
        StatusCode::TOO_MANY_REQUESTS,
        [(header::RETRY_AFTER, "1")],
        "Request limit exceeded",
    )
        .into_response()
}
pub async fn protect(
    State(limits): State<Protection>,
    request: Request<Body>,
    next: Next,
) -> Response {
    if request.uri().to_string().len() > 4096 {
        return (StatusCode::URI_TOO_LONG, "Request URI too long").into_response();
    }
    // Read-only server: no inbound request bodies required.
    if request.headers().contains_key(header::TRANSFER_ENCODING)
        || request
            .headers()
            .get(header::CONTENT_LENGTH)
            .is_some_and(|v| v.as_bytes() != b"0")
    {
        return (StatusCode::BAD_REQUEST, "Request bodies are not accepted").into_response();
    }
    // Health probes get their own path and do not consume the shared client budget.
    if matches!(request.uri().path(), "/healthz" | "/readyz") {
        return next.run(request).await;
    }
    if !limits.general.lock().map(|mut b| b.take()).unwrap_or(false) {
        return limited();
    }
    if request.uri().path() == "/api/v1/download"
        && !limits
            .downloads
            .lock()
            .map(|mut b| b.take())
            .unwrap_or(false)
    {
        return limited();
    }
    let Ok(_permit) = limits.concurrent.clone().try_acquire_owned() else {
        return limited();
    };
    match tokio::time::timeout(Duration::from_secs(5), next.run(request)).await {
        Ok(r) => r,
        Err(_) => (StatusCode::REQUEST_TIMEOUT, "Request timed out").into_response(),
    }
}
