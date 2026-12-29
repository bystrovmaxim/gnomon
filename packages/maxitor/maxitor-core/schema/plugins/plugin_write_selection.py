"""Install a read-only SDK function under the organization's configured schema."""

# CoreSchemas supplies the registry and organization namespaces in this order at migration time.
SELECTION = """DO $install$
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
$install$;"""
