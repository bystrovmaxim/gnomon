"""The platform keeps only process verifiers and the extension owns its private objects."""

from maxitor.core import migrate
from maxitor.core.datamodel.platform.event_service_key import EventServiceKeyCoreEntity
from schema.build import compile_schema
from schema.platform.event_service_keys import event_service_keys


def test_platform_verifiers_snapshot_and_entity_agree():
    ddl = (migrate.MIGRATIONS / "platform/0004_event_service_keys.sql").read_text()
    assert compile_schema()["event_service_keys"] == ddl
    assert {f.name: f.comment for f in event_service_keys.c} == {
        name: field.description for name, field in EventServiceKeyCoreEntity.model_fields.items()
    }
    assert "UNIQUE (process_name)" in ddl and "UNIQUE (key_hash)" in ddl
    assert "secret" not in ddl and "GRANT" not in ddl


def test_one_interval_has_two_required_installations_in_one_organization():
    from maxitor.core.datamodel.plugins import organization_plugin_core_entity as models
    from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity
    from maxitor.core.plugins import entities
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES
    from schema.plugins.plugin_event_periods import plugin_event_periods as table

    for name in ("OrganizationPluginCoreEntity", "OrganizationPluginLifecycle", "OrganizationPluginStateEntity"):
        assert getattr(entities, name) is getattr(models, name)
        assert getattr(models, name).__module__ == models.__name__
    ddl = compile_schema()["plugin_event_periods"]
    assert (migrate.MIGRATIONS / "plugins/0014_plugin_event_periods.sql").read_text() == ddl
    assert PluginEventPeriodCoreEntity in REGISTRY_ENTITIES
    assert table.c.id.default is None and table.c.id.server_default is None
    assert {c.name for c in table.c if c.nullable} == {"ended_at", "updated_at", "reconciled_at", "revoked_at"}
    assert all(i.info["description"] for i in table.indexes)
    assert "EXCLUDE USING gist" in ddl and "ON DELETE CASCADE" not in ddl
    fields = PluginEventPeriodCoreEntity.model_fields
    for role in ("subscriber", "provider"):
        key = role + "_organization_plugin_id"
        fk, = table.c[key].foreign_keys
        assert fk.constraint.column_keys == ["organization_id", key]
        assert [e.column.name for e in fk.constraint.elements] == ["organization_id", "id"]
        back = "periods_as_" + role
        assert fields[role].is_required() and fields[role].metadata[0].field_name == back
        inverse = models.OrganizationPluginCoreEntity.model_fields[back]
        assert inverse.metadata[0].field_name == role
        assert "AssociationMany" in str(inverse.annotation) and "AssociationOne" in str(fields[role].annotation)
    assert {c.name.removesuffix("_organization_plugin_id").removesuffix("_code"): c.comment for c in table.c} == {
        name: field.description for name, field in fields.items()
    }
