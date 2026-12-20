CREATE TABLE plugin_reference_targets (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    target_type TEXT NOT NULL,
    contract_version INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT plugin_reference_target_identity UNIQUE (plugin_version_id, target_type)
);
COMMENT ON TABLE plugin_reference_targets IS 'A public reference target declared by one reviewed release.';
COMMENT ON COLUMN plugin_reference_targets.id IS 'Stable declaration identity.';
COMMENT ON COLUMN plugin_reference_targets.plugin_version_id IS 'Owner release declaring the public type.';
COMMENT ON COLUMN plugin_reference_targets.target_type IS 'Public type of the protected object.';
COMMENT ON COLUMN plugin_reference_targets.contract_version IS 'Version of the reference declaration contract.';
COMMENT ON COLUMN plugin_reference_targets.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_reference_targets.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_reference_target_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    target_type TEXT NOT NULL,
    contract_version INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_reference_target_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_reference_target_versions IS 'History of each declared reference target type.';
COMMENT ON COLUMN plugin_reference_target_versions.id IS 'Stable row identity from plugin_reference_targets.';
COMMENT ON COLUMN plugin_reference_target_versions.valid_from_at IS 'Inclusive start of this release period.';
COMMENT ON COLUMN plugin_reference_target_versions.valid_to_at IS 'Exclusive end. NULL for the current period.';
COMMENT ON COLUMN plugin_reference_target_versions.valid_during IS 'Period of validity for overlap checks.';
COMMENT ON COLUMN plugin_reference_target_versions.author_id IS 'Opening actor. NULL for a system change.';
COMMENT ON COLUMN plugin_reference_target_versions.operation IS 'Operation that opened the period.';
COMMENT ON COLUMN plugin_reference_target_versions.closed_by IS 'Closing actor. NULL while open or for a system change.';
COMMENT ON COLUMN plugin_reference_target_versions.closed_operation IS 'Operation that ended the period. NULL while open.';
COMMENT ON COLUMN plugin_reference_target_versions.plugin_version_id IS 'Owner release declaring the public type.';
COMMENT ON COLUMN plugin_reference_target_versions.target_type IS 'Public type of the protected object.';
COMMENT ON COLUMN plugin_reference_target_versions.contract_version IS 'Version of the reference declaration contract.';
COMMENT ON COLUMN plugin_reference_target_versions.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_reference_target_versions.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_reference_uses (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    owner_passport_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    source_type TEXT NOT NULL,
    relation TEXT NOT NULL,
    contract_version INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT plugin_reference_use_identity UNIQUE (plugin_version_id, owner_passport_id, target_type, source_type, relation)
);
COMMENT ON TABLE plugin_reference_uses IS 'A protected reference use declared by one reviewed release.';
COMMENT ON COLUMN plugin_reference_uses.id IS 'Stable declaration identity.';
COMMENT ON COLUMN plugin_reference_uses.plugin_version_id IS 'Consumer release declaring the use.';
COMMENT ON COLUMN plugin_reference_uses.owner_passport_id IS 'Full passport identity of the expected owner.';
COMMENT ON COLUMN plugin_reference_uses.target_type IS 'Public type of the protected object.';
COMMENT ON COLUMN plugin_reference_uses.source_type IS 'Consumer type that holds the reference.';
COMMENT ON COLUMN plugin_reference_uses.relation IS 'Named relationship from the source to the target.';
COMMENT ON COLUMN plugin_reference_uses.contract_version IS 'Version of the reference declaration contract.';
COMMENT ON COLUMN plugin_reference_uses.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_reference_uses.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_reference_use_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    owner_passport_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    source_type TEXT NOT NULL,
    relation TEXT NOT NULL,
    contract_version INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_reference_use_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_reference_use_versions IS 'History of each declared reference use.';
COMMENT ON COLUMN plugin_reference_use_versions.id IS 'Stable row identity from plugin_reference_uses.';
COMMENT ON COLUMN plugin_reference_use_versions.valid_from_at IS 'Inclusive start of this release period.';
COMMENT ON COLUMN plugin_reference_use_versions.valid_to_at IS 'Exclusive end. NULL for the current period.';
COMMENT ON COLUMN plugin_reference_use_versions.valid_during IS 'Period of validity for overlap checks.';
COMMENT ON COLUMN plugin_reference_use_versions.author_id IS 'Opening actor. NULL for a system change.';
COMMENT ON COLUMN plugin_reference_use_versions.operation IS 'Operation that opened the period.';
COMMENT ON COLUMN plugin_reference_use_versions.closed_by IS 'Closing actor. NULL while open or for a system change.';
COMMENT ON COLUMN plugin_reference_use_versions.closed_operation IS 'Operation that ended the period. NULL while open.';
COMMENT ON COLUMN plugin_reference_use_versions.plugin_version_id IS 'Consumer release declaring the use.';
COMMENT ON COLUMN plugin_reference_use_versions.owner_passport_id IS 'Full passport identity of the expected owner.';
COMMENT ON COLUMN plugin_reference_use_versions.target_type IS 'Public type of the protected object.';
COMMENT ON COLUMN plugin_reference_use_versions.source_type IS 'Consumer type that holds the reference.';
COMMENT ON COLUMN plugin_reference_use_versions.relation IS 'Named relationship from the source to the target.';
COMMENT ON COLUMN plugin_reference_use_versions.contract_version IS 'Version of the reference declaration contract.';
COMMENT ON COLUMN plugin_reference_use_versions.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_reference_use_versions.updated_at IS 'Time of last change. NULL until the first update.';

ALTER TABLE plugin_reference_targets ADD CONSTRAINT plugin_reference_target_release FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id) ON DELETE NO ACTION ON UPDATE NO ACTION;
ALTER TABLE plugin_reference_uses ADD CONSTRAINT plugin_reference_use_release FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id) ON DELETE NO ACTION ON UPDATE NO ACTION;
CREATE UNIQUE INDEX plugin_reference_target_versions_open ON plugin_reference_target_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_reference_target_versions_open IS 'At most one open period per target declaration.';
CREATE INDEX plugin_reference_uses_by_owner ON plugin_reference_uses (owner_passport_id);
COMMENT ON INDEX plugin_reference_uses_by_owner IS 'Find releases using this owner on a change of selection.';
CREATE UNIQUE INDEX plugin_reference_use_versions_open ON plugin_reference_use_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_reference_use_versions_open IS 'At most one open period per use declaration.';

REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON plugin_reference_targets, plugin_reference_target_versions FROM CURRENT_USER;
GRANT SELECT, INSERT ON plugin_reference_targets, plugin_reference_target_versions TO maxitor_installer;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON plugin_reference_uses, plugin_reference_use_versions FROM CURRENT_USER;
GRANT SELECT, INSERT ON plugin_reference_uses, plugin_reference_use_versions TO maxitor_installer;
