"""Database enforcement at the installer transition. The core owns the grant records."""

ACTIVATION_GUARD = """CREATE FUNCTION require_journal_approval() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $guard$
DECLARE
    permitted boolean;
BEGIN
    EXECUTE format(
        'SELECT p.passport_id <> ''io.github.bystrovmaxim.event-log'' OR EXISTS (
             SELECT 1 FROM %1$I.organization_journal_grants g
             JOIN %1$I.plugin_event_journals j ON j.plugin_version_id = g.plugin_version_id
             WHERE g.organization_id = $1 AND g.organization_plugin_id = $2
               AND g.plugin_version_id = v.id AND g.wheel_digest = v.sha256
               AND g.ended_at IS NULL AND g.started_at <= clock_timestamp()
               AND j.scope = ''organization'')
         FROM %1$I.plugin_version v JOIN %1$I.plugin p ON p.id = v.plugin_id
         WHERE v.id = $3 AND p.id = $4', TG_TABLE_SCHEMA)
    INTO permitted USING NEW.organization_id, NEW.id, NEW.plugin_version_id, NEW.plugin_id;
    IF permitted IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'journal_approval' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$guard$;
COMMENT ON FUNCTION require_journal_approval() IS 'Recheck the exact release grant at activation without giving the installer access to grants.';
REVOKE ALL ON FUNCTION require_journal_approval() FROM PUBLIC;
CREATE TRIGGER journal_approval_on_activation
BEFORE INSERT OR UPDATE OF state, plugin_version_id ON organization_plugin
FOR EACH ROW WHEN (NEW.state = 'enabled') EXECUTE FUNCTION require_journal_approval();
COMMENT ON TRIGGER journal_approval_on_activation ON organization_plugin IS 'An enabled journal must have approval for its current wheel.';
"""
