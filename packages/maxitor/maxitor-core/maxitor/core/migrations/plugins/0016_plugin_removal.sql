CREATE TABLE plugin_removal_scopes (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    organization_plugin_id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    wheel_digest TEXT NOT NULL,
    layout_digest TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    CONSTRAINT plugin_removal_scope_pk PRIMARY KEY (id),
    CONSTRAINT plugin_removal_installation FOREIGN KEY(organization_id, organization_plugin_id) REFERENCES organization_plugin (organization_id, id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT plugin_removal_release FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id) ON DELETE NO ACTION ON UPDATE NO ACTION
);
COMMENT ON TABLE plugin_removal_scopes IS 'A verified release included at removal acceptance.';
COMMENT ON COLUMN plugin_removal_scopes.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_removal_scopes.organization_id IS 'Organization component of the installation key.';
COMMENT ON COLUMN plugin_removal_scopes.organization_plugin_id IS 'Installation whose removal was accepted.';
COMMENT ON COLUMN plugin_removal_scopes.plugin_version_id IS 'Distinct release used by this installation.';
COMMENT ON COLUMN plugin_removal_scopes.wheel_digest IS 'Digest of the reviewed wheel.';
COMMENT ON COLUMN plugin_removal_scopes.layout_digest IS 'Digest of the verified physical storage layout.';
COMMENT ON COLUMN plugin_removal_scopes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_removal_scopes.updated_at IS 'Time of last change. NULL until the first update.';
CREATE INDEX plugin_removal_by_release ON plugin_removal_scopes (plugin_version_id);
COMMENT ON INDEX plugin_removal_by_release IS 'Find accepted installations using a specific release.';
CREATE UNIQUE INDEX plugin_removal_membership ON plugin_removal_scopes (organization_id, organization_plugin_id, plugin_version_id);
COMMENT ON INDEX plugin_removal_membership IS 'Include a release once even after a rollback.';
COMMENT ON CONSTRAINT plugin_removal_installation ON plugin_removal_scopes IS 'Bind removal to the same organization and installation.';
COMMENT ON CONSTRAINT plugin_removal_release ON plugin_removal_scopes IS 'Retain the exact reviewed release.';
COMMENT ON CONSTRAINT plugin_removal_scope_pk ON plugin_removal_scopes IS 'Identify one immutable release record.';

REVOKE UPDATE, DELETE, TRUNCATE ON plugin_removal_scopes FROM CURRENT_USER;
GRANT SELECT ON plugin_removal_scopes TO maxitor_installer;

DO $install$
DECLARE
    registry name := (current_schemas(false))[1];
    org name := (current_schemas(false))[2];
BEGIN
    EXECUTE format($ddl$
        CREATE FUNCTION %1$I.plugin_write_selection(uuid)
        RETURNS TABLE(installation_id uuid, release_id uuid, state text, enabled_since timestamptz)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $body$
            WITH RECURSIVE history AS (
                SELECT op.id, op.plugin_version_id, op.state, h.valid_from_at
                FROM %2$I.organization_plugin op
                JOIN %2$I.plugin_version v ON v.id = op.plugin_version_id AND v.plugin_id = op.plugin_id
                JOIN %2$I.organization_plugin_versions h
                  ON h.organization_id = op.organization_id AND h.id = op.id
                 AND h.plugin_version_id = op.plugin_version_id AND h.plugin_id = op.plugin_id
                 AND h.valid_to_at IS NULL AND h.state = 'enabled'
                WHERE op.organization_id = $1 AND op.state = 'enabled'
                  AND v.database_user = session_user AND v.deployed_at IS NOT NULL
              UNION ALL
                SELECT current_period.id, current_period.plugin_version_id, current_period.state, h.valid_from_at
                FROM history current_period JOIN %2$I.organization_plugin_versions h
                  ON h.organization_id = $1 AND h.id = current_period.id
                 AND h.valid_to_at = current_period.valid_from_at AND h.valid_from_at < current_period.valid_from_at
                 AND h.state = 'enabled'
            )
            SELECT id, plugin_version_id, state, min(valid_from_at)
            FROM history GROUP BY id, plugin_version_id, state
        $body$
    $ddl$, org, registry);
    EXECUTE format('REVOKE ALL ON FUNCTION %I.plugin_write_selection(uuid) FROM PUBLIC', org);
    EXECUTE format('GRANT EXECUTE ON FUNCTION %I.plugin_write_selection(uuid) TO maxitor_plugin', org);
    EXECUTE format('COMMENT ON FUNCTION %I.plugin_write_selection(uuid) IS '
                   '''Current writable installation of the calling deployment in the given organization.''', org);
END
$install$;
