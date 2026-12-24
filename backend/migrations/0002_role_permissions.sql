-- NOLOGIN roles are created by the administrator, never by the public API.
DO $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_read') THEN
   CREATE ROLE observatory_read NOLOGIN;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_write') THEN
   CREATE ROLE observatory_write NOLOGIN;
 END IF;
END $$;
REVOKE ALL ON catalog_publication, catalog_record, catalog_active FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO observatory_read, observatory_write;
GRANT SELECT ON catalog_publication, catalog_record, catalog_active TO observatory_read, observatory_write;
GRANT INSERT ON catalog_publication, catalog_record, catalog_active TO observatory_write;
GRANT UPDATE (publication_id) ON catalog_active TO observatory_write;
