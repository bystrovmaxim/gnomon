CREATE TABLE enabled_extensions (
    id UUID NOT NULL,
    extension_key TEXT NOT NULL,
    package_name TEXT NOT NULL,
    version TEXT NOT NULL,
    wheel_sha256 TEXT NOT NULL,
    generation TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT enabled_extensions_key_unique UNIQUE (extension_key),
    CONSTRAINT enabled_extensions_package_unique UNIQUE (package_name)
);
COMMENT ON TABLE enabled_extensions IS 'One installed release per extension identifier. All organizations share the same selection.';
COMMENT ON COLUMN enabled_extensions.id IS 'Stable row identity assigned at first activation.';
COMMENT ON COLUMN enabled_extensions.extension_key IS 'Stable ASCII identifier from the extension passport.';
COMMENT ON COLUMN enabled_extensions.package_name IS 'Normalized distribution owning the extension.';
COMMENT ON COLUMN enabled_extensions.version IS 'Release that last connected successfully.';
COMMENT ON COLUMN enabled_extensions.wheel_sha256 IS 'SHA-256 of the activated wheel bytes.';
COMMENT ON COLUMN enabled_extensions.generation IS 'Deployment selected at successful activation.';
COMMENT ON COLUMN enabled_extensions.created_at IS 'Time of first activation.';
COMMENT ON COLUMN enabled_extensions.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE enabled_extension_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    extension_key TEXT NOT NULL,
    package_name TEXT NOT NULL,
    version TEXT NOT NULL,
    wheel_sha256 TEXT NOT NULL,
    generation TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT enabled_extension_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE enabled_extension_versions IS 'History of each successfully activated extension.';
COMMENT ON COLUMN enabled_extension_versions.id IS 'Stable row identity from enabled_extensions.';
COMMENT ON COLUMN enabled_extension_versions.valid_from_at IS 'Inclusive start of this release period.';
COMMENT ON COLUMN enabled_extension_versions.valid_to_at IS 'Exclusive end. NULL for the current period.';
COMMENT ON COLUMN enabled_extension_versions.valid_during IS 'Period of validity for overlap checks.';
COMMENT ON COLUMN enabled_extension_versions.author_id IS 'Opening actor. NULL for a system activation.';
COMMENT ON COLUMN enabled_extension_versions.operation IS 'Operation that opened the period.';
COMMENT ON COLUMN enabled_extension_versions.closed_by IS 'Closing actor. NULL while open or for a system change.';
COMMENT ON COLUMN enabled_extension_versions.closed_operation IS 'Operation that ended the period. NULL while open.';
COMMENT ON COLUMN enabled_extension_versions.extension_key IS 'Stable ASCII identifier from the extension passport.';
COMMENT ON COLUMN enabled_extension_versions.package_name IS 'Normalized distribution owning the extension.';
COMMENT ON COLUMN enabled_extension_versions.version IS 'Release that last connected successfully.';
COMMENT ON COLUMN enabled_extension_versions.wheel_sha256 IS 'SHA-256 of the activated wheel bytes.';
COMMENT ON COLUMN enabled_extension_versions.generation IS 'Deployment selected at successful activation.';
COMMENT ON COLUMN enabled_extension_versions.created_at IS 'Time of first activation.';
COMMENT ON COLUMN enabled_extension_versions.updated_at IS 'Last change time. NULL until the first update.';
CREATE UNIQUE INDEX enabled_extension_versions_open ON enabled_extension_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX enabled_extension_versions_open IS 'At most one open period per enabled extension.';
