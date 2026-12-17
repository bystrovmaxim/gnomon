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
