"""One history row per installation, independent progress and a fresh destination before reactivation."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.actions.read_removal_progress_action import ReadRemovalProgressResult
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController

from tests.test_plugins_deploy import ORG
from tests.test_plugins_deploy import World as Deployment
from tests.test_plugins_page import NOTES, TASKS, act, installed, org_id, page
from tests.test_plugins_storage import _storage

pytest_plugins = ("tests.test_plugins_page",)
REQUEST = datetime(2026, 11, 12, 8, tzinfo=UTC)
DONE = REQUEST + timedelta(hours=4)


@pytest.fixture
def history(monkeypatch, world):
    """Provide the registry projection and record whether a progress request holds a lifecycle transaction."""
    installed(world, NOTES)
    installed(world, TASKS)
    rows = world.plugins.tables["organization_plugin"]
    records = {}
    calls = []
    active = False
    read = world.plugins.installed
    transaction = world.plugins.transaction

    @asynccontextmanager
    async def observed():
        nonlocal active
        async with transaction():
            active = True
            try:
                yield
            finally:
                active = False

    async def listed(organization, query):
        return [row | records.get(row["row_id"], {}) for row in await read(organization, query)]

    async def progress(_controller, organization, identities):
        calls.append((active, organization, identities))
        return {
            key: ReadRemovalProgressResult(
                organization=organization, installation=key, available=True, remaining_records=index * 17,
                resumed=records[str(key)]["resumed"],
            )
            for index, key in enumerate(identities)
        }

    monkeypatch.setattr(world.plugins, "transaction", observed)
    monkeypatch.setattr(world.plugins, "installed", listed)
    monkeypatch.setattr(RemovalInspectionController, "progress", progress)
    for index, row in enumerate(rows):
        row["state"] = "removing"
        records[row["id"]] = dict(requested_by="Elena", requested_at=REQUEST, completed_at=None, resumed=bool(index))
    return rows, records, calls


def test_progress_is_one_read_after_unlock_for_matching_installations_only(world, history):
    rows, _, calls = history
    organization = UUID(org_id(world))
    first, second = (UUID(row["id"]) for row in rows)
    cards = page(world)["installed"]
    assert calls == [(False, organization, (first, second))]
    assert [card["state"] for card in cards] == ["removing", "removing"]
    assert [card["installation_id"] for card in cards] == [str(first), str(second)]
    assert [card["removal"]["remaining_records"] for card in cards] == [0, 17]
    assert [card["removal"]["resumed"] for card in cards] == [False, True]
    for card in cards:
        removal = card["removal"]
        assert removal["requested_by"] == "Elena" and card["installed_by"] == "Anna"
        assert datetime.fromisoformat(removal["requested_at"]) == REQUEST
        assert removal["completed_at"] is None
    assert len(page(world, "tasks")["installed"]) == 1
    assert calls[-1] == (False, organization, (second,))
    assert not page(world, "missing")["installed"]
    assert len(calls) == 2


@pytest.mark.parametrize("fault", ["absent", "timeout", "organization", "installation", "unavailable"])
def test_failed_or_stale_progress_never_invents_zero(monkeypatch, world, history, fault):
    async def progress(_controller, organization, identities):
        if fault == "timeout":
            raise TimeoutError
        if fault == "absent":
            return {}
        return {
            key: ReadRemovalProgressResult(
                organization=uuid4() if fault == "organization" else organization,
                installation=uuid4() if fault == "installation" else key,
                available=fault != "unavailable", remaining_records=0,
            )
            for key in identities
        }

    monkeypatch.setattr(RemovalInspectionController, "progress", progress)
    listed = page(world)
    assert listed["counts"]["installed"] == 2
    assert [r["removal"]["remaining_records"] for r in listed["installed"]] == [None, None]
    assert listed["installed"][1]["removal"]["resumed"]


def test_completed_removal_never_counts_a_same_release_reinstall_or_a_failed_drop(world, history):
    (old, dropped), records, calls = history
    old["state"] = dropped["state"] = "removed"
    records[old["id"]].update(completed_at=DONE, resumed=True)
    records.pop(dropped["id"])
    assert act(world, NOTES, "install") == (200, {"state": "installing"})
    world.plugins.set_state(org_id(world), NOTES, "enabled")
    listed = page(world)
    assert not calls
    new, = listed["installed"]
    previous, failed = listed["removed"]
    assert new["installation_id"] != previous["installation_id"] == old["id"]
    assert new["version"] == previous["version"]
    assert not new.get("removal") and not failed.get("removal")
    removal = previous["removal"]
    assert removal["requested_by"] == "Elena" and removal["resumed"]
    assert datetime.fromisoformat(removal["requested_at"]) == REQUEST
    assert datetime.fromisoformat(removal["completed_at"]) == DONE
    assert removal["remaining_records"] == 0


@pytest.mark.parametrize(("verb", "reason"), [
    ("install", "already_installed"), ("enable", "not_disabled"), ("retry", "not_failed"), ("drop", "not_failed"),
])
def test_removing_keeps_the_live_slot_and_refuses_other_mutations(world, history, verb, reason):
    row = history[0][0]
    assert act(world, NOTES, verb) == (409, {"error": reason, "state": "removing"})
    assert row["state"] == "removing" and len(world.plugins.tables["organization_plugin"]) == 2
    assert NOTES not in [offer["passport_id"] for offer in page(world)["marketplace"]]


async def test_history_uses_the_original_request_and_only_an_actual_takeover():
    store, connection = _storage()
    await store.open()
    await store.installed(ORG, "")
    await store.close()
    query, = connection.queries()
    assert "organization_plugin_versions" in query
    assert "h.id = op.id" in query and "h.organization_id = op.organization_id" in query
    assert "RemovePluginAction" in query and "CompletePluginRemovalAction" in query
    assert "RemovalTakeover" in query and "RemovalPickup" not in query
    assert "author_id" in query and "user_versions" in query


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


@pytest.mark.parametrize("operation", ["enable", "install"])
def test_a_stale_offering_cannot_reopen_a_removing_selection(world, monkeypatch, operation):
    installed(world, NOTES)
    world.plugins.set_state(org_id(world), NOTES, "removing")
    latest = world.plugins.plugin_for

    async def stale(organization, passport):
        current = await latest(organization, passport)
        if operation == "install":
            return dict(current, row_id=None, row_state=None)
        return dict(current, row_state="disabled")

    monkeypatch.setattr(world.plugins, "plugin_for", stale)
    assert act(world, NOTES, operation) == (409, {"error": "stale_review"})
    only, = world.plugins.tables["organization_plugin"]
    assert only["state"] == "removing"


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
