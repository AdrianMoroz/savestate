-- Immutable published snapshots. A single active pointer selects the public dataset.
CREATE TABLE catalog_publication (
    publication_id text PRIMARY KEY CHECK (publication_id ~ '^[0-9a-f]{64}$'),
    source_revision bigint NOT NULL CHECK (source_revision > 0),
    manifest jsonb NOT NULL,
    profile_manifest jsonb NOT NULL,
    record_count integer NOT NULL CHECK (record_count > 0),
    published_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE catalog_record (
    publication_id text NOT NULL REFERENCES catalog_publication(publication_id) ON DELETE RESTRICT,
    record_id text NOT NULL,
    source_row integer NOT NULL CHECK (source_row > 0),
    title text NOT NULL CHECK (length(title) > 0),
    source_state text NOT NULL CHECK (source_state IN ('At Risk','Dead','Fan-Resurrected','Fan-Preserved','Dev-Preserved')),
    record jsonb NOT NULL,
    profile jsonb NOT NULL,
    PRIMARY KEY (publication_id, record_id),
    UNIQUE (publication_id, source_row)
);
CREATE INDEX catalog_record_title_idx ON catalog_record(publication_id, title);
CREATE INDEX catalog_record_state_idx ON catalog_record(publication_id, source_state);

CREATE TABLE catalog_active (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    publication_id text NOT NULL REFERENCES catalog_publication(publication_id)
);
