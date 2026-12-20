"""Read the immutable declaration evidence of each listed or still installed release."""


def inventory_sql(namespace: str = "", *, scoped: bool = False, selected: bool = False) -> str:
    """Read one consistent snapshot, including legacy versions without any declaration rows."""
    prefix = namespace + "." if namespace else ""
    selection = ""
    scope = f"""WHERE v.state = 'active' OR EXISTS (SELECT 1 FROM {prefix}organization_plugin op
          WHERE op.plugin_version_id = v.id AND op.state IN ('enabled','disabled'))"""
    if selected:
        scope = "WHERE v.id = ANY($1::text[]::uuid[])"
    elif scoped:
        selection = """op.id::text AS installation, op.organization_id::text, op.state AS installation_state,
                        v.state AS release_state,"""
        scope = f"""JOIN {prefix}organization_plugin op ON op.plugin_version_id = v.id AND op.plugin_id = p.id
          WHERE op.organization_id = $1 AND op.state <> 'removed' AND EXISTS (
            SELECT 1 FROM {prefix}organization_plugin sub
            JOIN {prefix}plugin_event_subscriptions rule ON rule.plugin_version_id = sub.plugin_version_id
            JOIN {prefix}plugin_optional_dependencies dep ON dep.plugin_version_id = rule.plugin_version_id
                 AND dep.passport_id = rule.writer_key
            WHERE sub.organization_id = op.organization_id AND sub.state <> 'removed'
              AND ($2::text IS NULL OR rule.writer_key = $2) AND ($3::uuid IS NULL OR sub.id = $3)
              AND (sub.id = op.id OR rule.writer_key = p.passport_id))"""
    return f"""
    SELECT {selection} v.id::text AS version_id, p.id::text AS plugin_id, v.sha256, v.version, v.core_range, p.passport_id, p.name,
      json_build_object(
        'dependencies', (SELECT json_agg(json_build_object('key', d.id, 'id', d.passport_id,
                         'version', d.version_range) ORDER BY d.passport_id)
                         FROM {prefix}plugin_dependency d WHERE d.plugin_version_id = v.id),
        'optional', (SELECT json_agg(json_build_object('key', d.id, 'id', d.passport_id,
                     'version', d.version_range, 'name', d.provider_name) ORDER BY d.passport_id)
                     FROM {prefix}plugin_optional_dependencies d WHERE d.plugin_version_id = v.id),
        'catalog', (SELECT json_agg(json_build_object('id', t.id, 'name', t.name, 'payload', t.payload_schema,
                     'digest', t.schema_digest, 'pairs', (SELECT json_agg(json_build_object(
                       'id', o.id, 'channel', o.channel_code, 'level', o.level_code) ORDER BY o.channel_code, o.level_code)
                       FROM {prefix}plugin_event_offers o WHERE o.plugin_event_type_id = t.id)) ORDER BY t.name)
                    FROM {prefix}plugin_event_types t WHERE t.plugin_version_id = v.id),
        'capture', (SELECT c.id FROM {prefix}plugin_event_captures c WHERE c.plugin_version_id = v.id),
        'rules', (SELECT json_agg(json_build_object(
                   'id', s.id, 'ordinal', s.ordinal,
                   'name_ids', (SELECT json_agg(n.id ORDER BY n.name) FROM {prefix}plugin_event_names n
                                WHERE n.plugin_event_subscription_id = s.id),
                   'from', s.writer_key, 'receiver', s.receiver, 'schema', s.receiver_schema,
                   'events', CASE WHEN s.any_event THEN to_json('any'::text) ELSE
                     (SELECT json_agg(n.name ORDER BY n.name) FROM {prefix}plugin_event_names n
                       WHERE n.plugin_event_subscription_id = s.id) END,
                   'channels', CASE WHEN s.any_channel THEN to_json('any'::text) ELSE
                     (SELECT json_agg(c.channel_code ORDER BY c.channel_code) FROM {prefix}plugin_event_channels c
                       WHERE c.plugin_event_subscription_id = s.id) END,
                   'levels', CASE WHEN s.any_level THEN to_json('any'::text) ELSE
                     (SELECT json_agg(l.level_code ORDER BY l.level_code) FROM {prefix}plugin_event_levels l
                       WHERE l.plugin_event_subscription_id = s.id) END) ORDER BY s.ordinal)
                  FROM {prefix}plugin_event_subscriptions s WHERE s.plugin_version_id = v.id),
        'journal', (SELECT json_build_object('id', j.id, 'receiver', j.receiver, 'scope', j.scope, 'schema', j.receiver_schema)
                    FROM {prefix}plugin_event_journals j WHERE j.plugin_version_id = v.id)
      )::text AS declarations
    FROM {prefix}plugin_version v
    JOIN {prefix}plugin p ON p.id = v.plugin_id
    {scope}
    ORDER BY p.passport_id, v.version
    """
