CREATE TABLE plugin_extension_requirements (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    extension_key TEXT NOT NULL,
    version_range TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT plugin_extension_requirement_unique UNIQUE (plugin_version_id, extension_key),
    CONSTRAINT plugin_extension_requirement_owner FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_extension_requirements IS 'One required extension and range from a plugin version.';
COMMENT ON COLUMN plugin_extension_requirements.id IS 'Stable requirement identity.';
COMMENT ON COLUMN plugin_extension_requirements.plugin_version_id IS 'Plugin version that declares this requirement.';
COMMENT ON COLUMN plugin_extension_requirements.extension_key IS 'Extension identifier from the plugin passport.';
COMMENT ON COLUMN plugin_extension_requirements.version_range IS 'Accepted versions exactly as declared.';
COMMENT ON COLUMN plugin_extension_requirements.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_extension_requirements.updated_at IS 'Time of last change. NULL until the first update.';
CREATE INDEX plugin_extension_requirements_by_key ON plugin_extension_requirements (extension_key);
COMMENT ON INDEX plugin_extension_requirements_by_key IS 'Find all versions requiring an extension.';

CREATE TABLE plugin_extension_requirement_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    extension_key TEXT NOT NULL,
    version_range TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_extension_requirement_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_extension_requirement_versions IS 'History of each declared extension requirement.';
COMMENT ON COLUMN plugin_extension_requirement_versions.id IS 'Stable row identity from plugin_extension_requirements.';
COMMENT ON COLUMN plugin_extension_requirement_versions.valid_from_at IS 'Inclusive start of this release period.';
COMMENT ON COLUMN plugin_extension_requirement_versions.valid_to_at IS 'Exclusive end. NULL for the current period.';
COMMENT ON COLUMN plugin_extension_requirement_versions.valid_during IS 'Period of validity for overlap checks.';
COMMENT ON COLUMN plugin_extension_requirement_versions.author_id IS 'Opening actor. NULL for a system change.';
COMMENT ON COLUMN plugin_extension_requirement_versions.operation IS 'Operation that opened the period.';
COMMENT ON COLUMN plugin_extension_requirement_versions.closed_by IS 'Closing actor. NULL while open or for a system change.';
COMMENT ON COLUMN plugin_extension_requirement_versions.closed_operation IS 'Operation that ended the period. NULL while open.';
COMMENT ON COLUMN plugin_extension_requirement_versions.plugin_version_id IS 'Plugin version that declares this requirement.';
COMMENT ON COLUMN plugin_extension_requirement_versions.extension_key IS 'Extension identifier from the plugin passport.';
COMMENT ON COLUMN plugin_extension_requirement_versions.version_range IS 'Accepted versions exactly as declared.';
COMMENT ON COLUMN plugin_extension_requirement_versions.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_extension_requirement_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_extension_requirement_versions_open ON plugin_extension_requirement_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_extension_requirement_versions_open IS 'At most one open period per requirement.';

GRANT SELECT, INSERT ON plugin_extension_requirements, plugin_extension_requirement_versions TO maxitor_installer;
