#!/bin/sh
set -eu
# Executed only by the database container's initialization script / administrator.
# psql format %L quotes credentials safely. Do not log environment values.
: "${APP_DB_PASSWORD:?missing reader password}"
: "${PUBLISHER_DB_PASSWORD:?missing publisher password}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv reader_password APP_DB_PASSWORD
\getenv writer_password PUBLISHER_DB_PASSWORD
DO $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_read') THEN CREATE ROLE observatory_read NOLOGIN; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_write') THEN CREATE ROLE observatory_write NOLOGIN; END IF;
END $$;
SELECT format('CREATE ROLE observatory_reader LOGIN PASSWORD %L', :'reader_password') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_reader') \gexec
SELECT format('CREATE ROLE observatory_publisher LOGIN PASSWORD %L', :'writer_password') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='observatory_publisher') \gexec
SELECT format('ALTER ROLE observatory_reader PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'reader_password') \gexec
SELECT format('ALTER ROLE observatory_publisher PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'writer_password') \gexec
GRANT observatory_read TO observatory_reader;
GRANT observatory_write TO observatory_publisher;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC',current_database()) \gexec
SQL
