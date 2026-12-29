"""Check removal entities and storage against the deployed and offline schemas."""

from __future__ import annotations

from typing import Any

import pytest
from maxitor.core.migrate import MIGRATIONS
from maxitor.core.schemas import CoreSchemas

from tests.recording_database import recording_pool


def test_removal_scope_model_and_snapshot_agree() -> None:
    from maxitor.core.plugins.entities import (
        OrganizationPluginCoreEntity,
        PluginRemovalScopeCoreEntity,
        PluginVersionCoreEntity,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES
    from schema.plugins.plugin_removal_scopes import plugin_removal_scopes as table
    from sqlalchemy import Text

    from tests.schema_parity import assert_parity

    links = {"installation": "organization_plugin_id", "plugin_version": "plugin_version_id"}
    model = PluginRemovalScopeCoreEntity
    assert model in REGISTRY_ENTITIES
    assert "AccountCoreEntity" in str(OrganizationPluginCoreEntity.model_fields["author"].annotation)
    assert_parity(model, table, references=links)
    for name, parent in (("installation", OrganizationPluginCoreEntity), ("plugin_version", PluginVersionCoreEntity)):
        forward = model.model_fields[name]
        inverse = parent.model_fields["removal_scopes"]
        assert forward.is_required() and "AssociationOne" in str(forward.annotation)
        assert forward.metadata[0].field_name == "removal_scopes"
        assert inverse.metadata[0].field_name == name and "AssociationMany" in str(inverse.annotation)
    assert {tuple(key.column_keys): tuple(elem.target_fullname for elem in key.elements)
            for key in table.foreign_key_constraints} == {
        ("organization_id", "organization_plugin_id"): (
            "plugins.organization_plugin.organization_id", "plugins.organization_plugin.id",
        ),
        ("plugin_version_id",): ("plugins.plugin_version.id",),
    }
    assert all(fk.ondelete == fk.onupdate == "NO ACTION" for fk in table.foreign_key_constraints)
    assert all(c.default is c.server_default is None for c in table.c)
    assert all(i.info["description"] for i in table.indexes)
    assert any(i.unique and list(i.columns.keys()) == ["organization_id", *links.values()] for i in table.indexes)
    altered = table.to_metadata(type(table.metadata)(schema="plugins"))
    altered.c.created_at.type = Text()
    with pytest.raises(AssertionError, match="created_at"):
        assert_parity(model, altered, references=links)
    with pytest.raises(AssertionError, match="installation"):
        assert_parity(model, table, references={"plugin_version": "plugin_version_id"})


def test_removal_status_separates_an_unread_count_from_verified_zero() -> None:
    from uuid import uuid4

    from maxitor.core.datamodel.plugins.plugin_removal_status_core_entity import PluginRemovalStatusCoreEntity
    from maxitor.core.plugins.entities import PluginRemovalScopeCoreEntity
    from pydantic import ValidationError

    from aoa.action_machine.domain.exceptions import FieldNotLoadedError

    with pytest.raises(FieldNotLoadedError):
        _ = PluginRemovalScopeCoreEntity.partial(id=uuid4()).installation
    identity = uuid4()
    unknown = PluginRemovalStatusCoreEntity(id=identity, available=False, remaining=None)
    empty = PluginRemovalStatusCoreEntity(id=identity, available=True, remaining=0)
    assert unknown.remaining is None and empty.remaining == 0
    for available, remaining in ((False, 0), (True, None), (True, -1)):
        with pytest.raises(ValidationError):
            PluginRemovalStatusCoreEntity(id=identity, available=available, remaining=remaining)


def test_removal_sql_matches_the_offline_snapshot_and_scopes_access() -> None:
    from schema.build import compile_schema

    sql = compile_schema()["plugin_removal"]
    assert sql == (MIGRATIONS / "plugins/0016_plugin_removal.sql").read_text()
    assert "GRANT SELECT ON plugin_removal_scopes TO maxitor_installer" in sql
    assert "GRANT EXECUTE ON FUNCTION %I.plugin_write_selection(uuid) TO maxitor_plugin" in sql
    assert "REVOKE ALL ON FUNCTION %I.plugin_write_selection(uuid) FROM PUBLIC" in sql
    schemas = CoreSchemas(plugins="registry_94", organization="teams_94")
    assert schemas.search_path("plugins").startswith('"registry_94", "teams_94"')


async def test_removal_registry_shares_one_transaction_and_returns_linked_entities() -> None:
    from datetime import UTC, datetime
    from uuid import uuid4

    from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginRemovalScopeCoreEntity
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    from aoa.action_machine.domain import AssociationOne
    from aoa.action_machine.domain.exceptions import FieldNotLoadedError
    from aoa.action_machine.exceptions.transaction_prohibited_error import TransactionProhibitedError

    org, installation, plugin, version, actor = (uuid4() for _ in range(5))
    at = datetime.now(UTC)
    scope = PluginRemovalScopeCoreEntity(
        id=uuid4(), organization_id=org,
        installation=AssociationOne(id=str(installation)), plugin_version=AssociationOne(id=str(version)),
        wheel_digest="a" * 64, layout_digest="b" * 64, created_at=at, updated_at=None,
    )

    def answer(sql: str, values: tuple[Any, ...]) -> Any:
        assert values == (org, installation)
        if "FROM plugin_removal_scopes" in sql:
            return [dict(id=scope.id, organization_id=org, organization_plugin_id=installation, plugin_version_id=version,
                         wheel_digest=scope.wheel_digest, layout_digest=scope.layout_digest, created_at=at, updated_at=None)]
        row = dict(id=str(installation), organization_id=str(org), plugin_id=str(plugin), plugin_version_id=str(version),
                   state="disabled", installed_by=str(actor), created_at=at, updated_at=None)
        if "FROM organization_plugin_versions" in sql:
            return [dict(row, valid_from_at=at, valid_to_at=None, operation="disable", author_id=str(actor))]
        assert "FROM organization_plugin " in sql and "organization_id=$1" in sql and "id=$2" in sql
        return row

    pool, connection = recording_pool(answer)
    owner = PluginRegistryStorage(pool=pool)
    await owner.open()
    try:
        await owner.begin()
        child = PluginRegistryStorageWrapper(PluginRegistryStorageWrapper(owner))
        current = await child.removal_installation(org, installation)
        assert isinstance(current, OrganizationPluginCoreEntity) and current.state.current_state == "disabled"
        with pytest.raises(FieldNotLoadedError):
            _ = current.operation
        history, = await child.installation_intervals(org, installation)
        assert history.valid_from_at == at and history.valid_to_at is None and history.operation == "disable"
        assert history.author is not None and history.author.id == str(actor)
        await child.insert_removal_scope(scope)
        assert connection.statements[-1][1] == (scope.id, org, installation, version, "a" * 64, "b" * 64, at)
        stored, = await child.removal_scopes(org, installation)
        assert isinstance(stored, PluginRemovalScopeCoreEntity)
        assert stored.installation.id == str(installation) and stored.plugin_version.id == str(version)
        with pytest.raises(TransactionProhibitedError):
            await child.commit()
        assert connection.is_in_transaction()
    finally:
        if connection.is_in_transaction():
            await owner.rollback()
        await owner.close()
    assert connection.queries()[-1] == "ROLLBACK"
