use crate::catalog::{Catalog, Entry};
use anyhow::{Context, Result, ensure};
use sqlx::{PgPool, Row, postgres::PgPoolOptions, types::Json};

pub async fn connect(url: &str) -> Result<PgPool> {
    PgPoolOptions::new()
        .max_connections(5)
        .connect(url)
        .await
        .context("PostgreSQL connection failed")
}
pub async fn migrate(pool: &PgPool) -> Result<()> {
    sqlx::migrate!("./migrations")
        .run(pool)
        .await
        .context("database migration failed")?;
    Ok(())
}
pub async fn publish(pool: &PgPool, catalog: &Catalog) -> Result<bool> {
    let mut tx = pool.begin().await?;
    // Serialize publishers so the active pointer and immutable rows change atomically.
    sqlx::query("SELECT pg_advisory_xact_lock(190326031)")
        .execute(&mut *tx)
        .await?;
    let result = sqlx::query("INSERT INTO catalog_publication (publication_id,source_revision,manifest,profile_manifest,record_count)
        VALUES ($1,$2,$3,$4,$5) ON CONFLICT (publication_id) DO NOTHING")
        .bind(&catalog.id).bind(catalog.revision).bind(Json(&catalog.manifest)).bind(Json(&catalog.profile_manifest))
        .bind(i32::try_from(catalog.entries.len())?).execute(&mut *tx).await?;
    let inserted = result.rows_affected() == 1;
    if inserted {
        for e in &catalog.entries {
            sqlx::query("INSERT INTO catalog_record (publication_id,record_id,source_row,title,source_state,record,profile) VALUES ($1,$2,$3,$4,$5,$6,$7)")
                .bind(&catalog.id).bind(&e.record.record_id).bind(e.record.source_row).bind(&e.record.title).bind(&e.record.source_state)
                .bind(Json(&e.record)).bind(Json(&e.profile)).execute(&mut *tx).await?;
        }
    }
    let count: i64 =
        sqlx::query_scalar("SELECT count(*) FROM catalog_record WHERE publication_id=$1")
            .bind(&catalog.id)
            .fetch_one(&mut *tx)
            .await?;
    ensure!(
        count == catalog.entries.len() as i64,
        "publication row count mismatch"
    );
    sqlx::query(
        "INSERT INTO catalog_active(singleton,publication_id) VALUES (true,$1)
        ON CONFLICT (singleton) DO UPDATE SET publication_id=EXCLUDED.publication_id",
    )
    .bind(&catalog.id)
    .execute(&mut *tx)
    .await?;
    tx.commit().await?;
    Ok(inserted)
}
pub async fn load_active(pool: &PgPool) -> Result<Catalog> {
    let p = sqlx::query("SELECT p.publication_id,p.manifest,p.profile_manifest,p.record_count
        FROM catalog_active a JOIN catalog_publication p ON p.publication_id=a.publication_id WHERE a.singleton")
        .fetch_optional(pool).await?.context("no active dataset; run publish first")?;
    let id: String = p.try_get("publication_id")?;
    let manifest: Json<serde_json::Value> = p.try_get("manifest")?;
    let profile_manifest: Json<serde_json::Value> = p.try_get("profile_manifest")?;
    let expected: i32 = p.try_get("record_count")?;
    let records = sqlx::query(
        "SELECT record,profile FROM catalog_record WHERE publication_id=$1 ORDER BY source_row",
    )
    .bind(&id)
    .fetch_all(pool)
    .await?;
    let mut entries = Vec::with_capacity(records.len());
    for r in records {
        let record: Json<crate::catalog::SourceRecord> = r.try_get("record")?;
        let profile: Json<crate::catalog::Profile> = r.try_get("profile")?;
        entries.push(Entry {
            record: record.0,
            profile: profile.0,
        });
    }
    ensure!(
        entries.len() == usize::try_from(expected)?,
        "database record count mismatch"
    );
    let catalog = Catalog::new(manifest.0, profile_manifest.0, entries)?;
    catalog.validate_id(&id)?;
    Ok(catalog)
}

/// Require the dedicated non-administrative group role (not the database owner).
pub async fn assert_role(pool: &PgPool, expected: &str) -> Result<()> {
    let allowed: bool = sqlx::query_scalar("SELECT NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls) AND pg_has_role(current_user,$1,'MEMBER') AND NOT pg_has_role(current_user,$2,'MEMBER') AND NOT pg_has_role(current_user,d.datdba,'MEMBER') FROM pg_roles r CROSS JOIN pg_database d WHERE r.rolname=current_user AND d.datname=current_database()")
        .bind(expected).bind(if expected=="observatory_read" {"observatory_write"} else {"observatory_read"}).fetch_one(pool).await?;
    ensure!(
        allowed,
        "expected a dedicated least-privilege database login"
    );
    // Prevent accidental broad grants even when login group membership looks correct.
    let dangerous: bool = sqlx::query_scalar("SELECT has_schema_privilege(current_user,'public','CREATE') OR has_table_privilege(current_user,'catalog_record','UPDATE,DELETE,TRUNCATE') OR has_table_privilege(current_user,'catalog_publication','UPDATE,DELETE,TRUNCATE') OR has_table_privilege(current_user,'catalog_active','DELETE,TRUNCATE')").fetch_one(pool).await?;
    ensure!(!dangerous, "database login has excess privileges");
    if expected == "observatory_read" {
        let writes:bool=sqlx::query_scalar("SELECT has_table_privilege(current_user,'catalog_record','INSERT') OR has_table_privilege(current_user,'catalog_publication','INSERT') OR has_table_privilege(current_user,'catalog_active','INSERT,UPDATE') OR has_column_privilege(current_user,'catalog_active','publication_id','UPDATE')").fetch_one(pool).await?;
        ensure!(!writes, "reader has unintended write privileges");
    }
    Ok(())
}
