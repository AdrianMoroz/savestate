use preservation_observatory::{catalog::Catalog, db};
use std::path::Path;
/// Run against a disposable PostgreSQL cluster only. Creates test login roles.
#[tokio::test]
#[ignore = "requires TEST_DATABASE_URL pointing to a dedicated test database"]
async fn publish_is_idempotent_and_loads_same_checksum() {
    let url = std::env::var("TEST_DATABASE_URL").expect("set TEST_DATABASE_URL");
    let admin = db::connect(&url).await.unwrap();
    db::migrate(&admin).await.unwrap();
    sqlx::raw_sql("CREATE ROLE test_reader LOGIN PASSWORD 'reader-ci-test'; CREATE ROLE test_publisher LOGIN PASSWORD 'writer-ci-test'; GRANT observatory_read TO test_reader; GRANT observatory_write TO test_publisher;").execute(&admin).await.unwrap();
    let mut reader_url = url::Url::parse(&url).unwrap();
    reader_url.set_username("test_reader").unwrap();
    reader_url.set_password(Some("reader-ci-test")).unwrap();
    let mut writer_url = reader_url.clone();
    writer_url.set_username("test_publisher").unwrap();
    writer_url.set_password(Some("writer-ci-test")).unwrap();
    let reader = db::connect(reader_url.as_str()).await.unwrap();
    let writer = db::connect(writer_url.as_str()).await.unwrap();
    assert!(db::assert_role(&admin, "observatory_read").await.is_err());
    assert!(db::assert_role(&admin, "observatory_write").await.is_err());
    db::assert_role(&reader, "observatory_read").await.unwrap();
    db::assert_role(&writer, "observatory_write").await.unwrap();
    assert!(db::assert_role(&writer, "observatory_read").await.is_err());
    assert!(db::assert_role(&reader, "observatory_write").await.is_err());
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../dataset");
    let c = Catalog::from_dir(&dir).unwrap();
    db::publish(&writer, &c).await.unwrap();
    assert!(!db::publish(&writer, &c).await.unwrap());
    let saved = db::load_active(&reader).await.unwrap();
    assert_eq!(saved.id, c.id);
    assert_eq!(saved.stats(), c.stats());
    for statement in [
        "DELETE FROM catalog_record WHERE false",
        "UPDATE catalog_record SET title='test' WHERE false",
        "TRUNCATE catalog_active",
        "CREATE TABLE public.should_not_create(id int)",
        "INSERT INTO catalog_active SELECT * FROM catalog_active WHERE false",
        "UPDATE catalog_active SET publication_id=publication_id WHERE false",
    ] {
        assert!(
            sqlx::query(statement).execute(&reader).await.is_err(),
            "reader accepted: {statement}"
        );
    }
    for statement in [
        "DELETE FROM catalog_record WHERE false",
        "UPDATE catalog_record SET title='test' WHERE false",
        "TRUNCATE catalog_active",
        "CREATE TABLE public.should_not_create(id int)",
    ] {
        assert!(
            sqlx::query(statement).execute(&writer).await.is_err(),
            "writer accepted: {statement}"
        );
    }
    reader.close().await;
    writer.close().await;
    admin.close().await;
}
