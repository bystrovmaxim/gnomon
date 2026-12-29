"""Only a verified empty destination may receive a new installation or a handover."""

from uuid import UUID, uuid4

import pytest

from tests.test_plugins_deploy import ORG
from tests.test_plugins_deploy import World as Deployment


@pytest.mark.parametrize("fault", ["live", "history", "admission", "missing", "unknown", "changed-role", "core-key"])
async def test_shared_release_must_be_verified_empty_before_it_is_enabled(tmp_path, fault):
    from tests.reference_admission_fixtures import deployed_site

    site = deployed_site(tmp_path, None) if fault == "admission" else Deployment(tmp_path, deployed="notes_0_4_0")
    original = site.connection.answer
    checks = []

    def answer(sql, args):
        value = original(sql, args)
        if "AS foreign_keys" in sql:
            checks.append("layout")
            if fault == "missing":
                return value[:-1]
            if fault == "unknown":
                return [*value, dict(value[0], id="unreviewed")]
            if fault == "core-key":
                return [dict(row, core_keys=()) for row in value]
        if "FROM plugin_version v JOIN plugin p" in sql and fault == "changed-role" and isinstance(value, dict):
            return dict(value, database_user="unrelated")
        if "WHERE EXISTS (SELECT 1 FROM" in sql and '"notes_0_4_0"' in sql:
            checks.append("empty")
            assert args == (UUID(ORG),)
            target = {"live": "note", "history": "note_versions", "admission": "reference_admissions"}.get(fault)
            return [{"id": target}] if target and f'"{target}"' in sql else []
        return value

    site.connection.answer = answer
    assert await site.run() == "failed"
    if fault in ("live", "history", "admission"):
        assert checks == ["layout", "empty"]
    else:
        assert "empty" not in checks
    assert not any(
        args[0] == "enabled" for sql, args in site.connection.statements if sql.startswith("UPDATE organization_plugin SET")
    )


async def test_a_verified_clean_destination_is_checked_inside_the_selection_transaction(tmp_path):
    site = Deployment(tmp_path, deployed="notes_0_4_0")
    assert await site.run() == "enabled"
    statements = site.queries()
    guard = next(i for i, sql in enumerate(statements) if "SELECT greatest" in sql)
    layout = next(i for i, sql in enumerate(statements) if "AS foreign_keys" in sql)
    empty = next(i for i, sql in enumerate(statements) if "WHERE EXISTS (SELECT 1 FROM" in sql and '"notes_0_4_0"' in sql)
    enabled = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE organization_plugin SET"))
    assert statements.index("BEGIN") < guard < layout < empty < enabled < statements.index("COMMIT")


@pytest.mark.parametrize("fault", ["removing", "replaced"])
async def test_handover_rechecks_the_enabled_installation_before_confirming_a_previous_switch(fault):
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
    from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
    from maxitor.core.plugins.entities import (
        OrganizationPluginCoreEntity,
        OrganizationPluginLifecycle,
        PluginVersionCoreEntity,
    )
    from maxitor.core.plugins.handover_controller import HandoverController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.plugin_installer.loop import INSTALLER
    from maxitor_plugin_sdk.events.machine import EventMachine
    from maxitor_plugin_sdk.events.sender import Sender
    from maxitor_plugin_sdk.events.writer_handover import WriterHandover

    scope = HandoverParams(
        organization=uuid4(), installation=uuid4(), source=uuid4(), target=uuid4(), digest="a" * 64,
    )
    sender = Sender("notes/1", None)
    control = HandoverController(scope, sender.owner, WriterHandover(sender), 1)
    control.committed = True
    store = Mock(spec=PluginRegistryStorage)
    store.transaction.return_value = AsyncMock()
    store.handover_installation.return_value = OrganizationPluginCoreEntity.partial(
        id=str(uuid4() if fault == "replaced" else scope.installation), organization_id=str(scope.organization),
        plugin_id=str(uuid4()), plugin_version_id=str(scope.target),
        state=OrganizationPluginLifecycle("removing" if fault == "removing" else "enabled"),
    )
    store.handover_version.return_value = PluginVersionCoreEntity.partial(id=str(scope.target), sha256=scope.digest)
    with pytest.raises(ValueError, match="installation unavailable"):
        await EventMachine().machine.run(
            INSTALLER, ControlledHandoverAction(), scope,
            {REGISTRY: store, "handover": control, INTAKE: EventIntakeController({})},
        )
    store.handover_version.assert_not_called()
    store.update.assert_not_called()
