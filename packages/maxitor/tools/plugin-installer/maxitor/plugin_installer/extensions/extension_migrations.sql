CREATE TABLE extension_migrations (
    id UUID NOT NULL,
    ordinal INTEGER NOT NULL,
    name TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    release_version TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT extension_migrations_ordinal_unique UNIQUE (ordinal),
    CONSTRAINT extension_migrations_name_unique UNIQUE (name)
);
COMMENT ON TABLE extension_migrations IS 'Committed migrations for this private extension schema.';
COMMENT ON COLUMN extension_migrations.id IS 'Record identity assigned by the migration runner.';
COMMENT ON COLUMN extension_migrations.ordinal IS 'Position in the ordered migration sequence.';
COMMENT ON COLUMN extension_migrations.name IS 'Unique migration filename relative to the package migration directory.';
COMMENT ON COLUMN extension_migrations.sha256 IS 'SHA-256 of the original migration bytes.';
COMMENT ON COLUMN extension_migrations.release_version IS 'Release that committed this migration and raised the schema floor.';
COMMENT ON COLUMN extension_migrations.created_at IS 'Time of the migration transaction.';
COMMENT ON COLUMN extension_migrations.updated_at IS 'NULL throughout the life of this append-only record.';
