use anyhow::{Context, Result, bail};
use preservation_observatory::{
    api::{self, AppState},
    catalog::Catalog,
    db,
};
use std::{env, path::PathBuf, sync::Arc, io::{Read, Write}, net::{TcpStream, SocketAddr}, time::Duration};
use tokio::net::TcpListener;

fn path_setting(key: &str, default: &str) -> PathBuf {
    env::var_os(key)
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(default))
}
async fn shutdown_signal() {
    #[cfg(unix)]
    {
        let mut terminate =
            tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
                .expect("install SIGTERM listener");
        tokio::select! { _=tokio::signal::ctrl_c()=>{}, _=terminate.recv()=>{} }
    }
    #[cfg(not(unix))]
    {
        let _ = tokio::signal::ctrl_c().await;
    }
}
/// Container health probe: fixed loopback destination, no shell or external curl.
fn healthcheck() -> Result<()> {
    let addr: SocketAddr = "127.0.0.1:8080".parse()?;
    let timeout = Duration::from_secs(3);
    let mut stream = TcpStream::connect_timeout(&addr, timeout)?;
    stream.set_read_timeout(Some(timeout))?;
    stream.set_write_timeout(Some(timeout))?;
    stream.write_all(b"GET /readyz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")?;
    let mut status = [0u8; 12];
    stream.read_exact(&mut status)?;
    anyhow::ensure!(&status == b"HTTP/1.1 200", "local service not ready");
    Ok(())
}
#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into()),
        )
        .init();
    let args: Vec<_> = env::args().skip(1).collect();
    let command = args.first().map(String::as_str).unwrap_or("serve");
    let demo = args.len() == 2 && args[1] == "--demo";
    if args.len() > 1 && !(command == "serve" && demo) {
        bail!("usage: preservation-observatory [validate|migrate|publish|healthcheck|serve [--demo]]");
    }
    let dataset = path_setting("DATASET_DIR", "../dataset");
    match command {
        "healthcheck" => healthcheck()?,
        "validate" => {
            let c = Catalog::from_dir(&dataset)?;
            println!("{}", serde_json::to_string_pretty(&c.stats())?);
        }
        "migrate" => {
            let url = env::var("DATABASE_URL").context("DATABASE_URL is required")?;
            let pool = db::connect(&url).await?;
            db::migrate(&pool).await?;
            println!("migrations complete");
        }
        "publish" => {
            let url = env::var("DATABASE_URL").context("DATABASE_URL is required")?;
            let c = Catalog::from_dir(&dataset)?;
            let pool = db::connect(&url).await?;
            db::assert_role(&pool, "observatory_write").await?;
            let new = db::publish(&pool, &c).await?;
            println!(
                "{}",
                serde_json::json!({"publication_id":c.id,"record_count":c.entries.len(),"new_publication":new})
            );
        }
        "serve" => {
            tracing::info!("startup: loading catalogue");
            let (catalog, mode) = if demo {
                (Catalog::from_dir(&dataset)?, "demo")
            } else {
                let url = env::var("DATABASE_URL")
                    .context("DATABASE_URL required; use serve --demo for bundled data")?;
                tracing::info!("startup: connecting reader");
                let pool = db::connect(&url).await.map_err(|_| anyhow::anyhow!("startup: reader connection failed"))?;
                tracing::info!("startup: checking reader role");
                db::assert_role(&pool, "observatory_read").await.map_err(|_| anyhow::anyhow!("startup: reader role validation failed"))?;
                tracing::info!("startup: loading active publication");
                let c = db::load_active(&pool).await.map_err(|_| anyhow::anyhow!("startup: active publication validation failed"))?;
                pool.close().await;
                (c, "postgresql")
            };
            let frontend = path_setting("FRONTEND_DIR", "../frontend/dist");
            let frontend = if frontend.join("index.html").is_file() {
                Some(frontend)
            } else {
                None
            };
            let bind = env::var("BIND_ADDR").unwrap_or_else(|_| "127.0.0.1:8080".into());
            tracing::info!("startup: binding HTTP listener");
            let listener = TcpListener::bind(&bind).await.map_err(|_| anyhow::anyhow!("startup: HTTP listener bind failed"))?;
            tracing::info!(address=%listener.local_addr()?,mode,records=catalog.entries.len(),revision=catalog.revision,"observatory ready");
            axum::serve(
                listener,
                api::router(
                    AppState {
                        catalog: Arc::new(catalog),
                        mode,
                    },
                    frontend,
                ),
            )
            .with_graceful_shutdown(shutdown_signal())
            .await?;
        }
        _ => bail!("unknown command; use validate, migrate, publish, healthcheck, or serve [--demo]"),
    }
    Ok(())
}
