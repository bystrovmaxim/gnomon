"""One accepted installation, two releases, no scheduler or completion permission."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from maxitor.core.datamodel.plugins.plugin_removal_scope_core_entity import PluginRemovalScopeCoreEntity
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.inspect_removal_scope_action import (
    InspectRemovalScopeAction,
    InspectRemovalScopeParams,
)
from maxitor.core.plugins.actions.remove_plugin_batch_action import RemovePluginBatchAction, RemovePluginBatchParams
from maxitor.core.plugins.entities import (
    OrganizationPluginCoreEntity,
    OrganizationPluginLifecycle,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    PluginVersionLifecycle,
)
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.wheel import WheelContents
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.exceptions.handle_error import HandleError


def relation(history, namespace="sample_1_0_0"):
    fields = ("valid_from_at", "valid_to_at", "valid_during", "author_id", "operation", "closed_by", "closed_operation")
    return RemovalTableCoreEntity(
        id="items_versions" if history else "items", namespace=namespace, foreign_keys=(),
        columns=(("organization_id", "id", *fields) if history else ("id", "organization_id"))
        + ("name", "created_at", "updated_at"),
        kinds=("uuid", "uuid") + (("timestamptz", "timestamptz", "tstzrange", "uuid", "text", "uuid", "text")
                                   if history else ()) + ("text", "timestamptz", "timestamptz"),
        primary_key=("organization_id", "id", "valid_from_at") if history else ("organization_id", "id"),
        update_columns=(), parents=(), indexed=True, owned=True, restricted=True,
        rights=("DELETE", "INSERT", "SELECT", "UPDATE"), definition=("test",), foreign_access=True,
    )


class Accepted:
    def __init__(self, passport="org.sample"):
        org, plugin, installed, old, release = (uuid4() for _ in range(5))
        self.target = RemovalTarget(organization=org, plugin=plugin, installation=installed, release=release,
                                    passport_id=passport)
        self.registry = PluginRegistryStorage(connection_params="postgresql://unused")
        for method in (
            "removal_releases", "installation_intervals", "preceding_installations", "removal_layout", "removal_scopes",
            "removal_installation", "has_removal_rows", "delete_removal_rows", "lock_removal",
        ):
            setattr(self.registry, method, AsyncMock())
        wheels = Mock(spec=WheelStorage)
        wheels.get_wrapper_class.return_value = None
        self.connections = {REGISTRY: PluginRegistryStorageWrapper(self.registry), WHEELS_CONNECTION_KEY: wheels}
        parent = PluginCoreEntity.partial(id=str(plugin), name="sample", passport_id=self.target.passport_id)
        start = datetime(2026, 1, 1, tzinfo=UTC)
        deployments, contents = [], {}
        for n, identity in enumerate((old, release), 1):
            version, namespace, digest = f"{n}.0.0", f"sample_{n}_0_0", str(n) * 64
            deployments.append(PluginVersionCoreEntity.partial(
                id=str(identity), plugin=AssociationOne(id=parent.id, entity=parent), version=version, sha256=digest,
                deployed_at=start, state=PluginVersionLifecycle("active"), schema_name=namespace, database_user="plg_" + namespace,
            ))
            contents[digest] = WheelContents("sample", version, {
                "id": passport, "name": "sample", "version": version, "database": {"schema": "schema.yaml"},
            }, {"schema.yaml": """schema: 1
tables:
  items:
    description: Items.
    columns:
      name: {type: text, nullable: false, description: Item name.}
"""}, guarded_writes=True)
        wheels.contents.side_effect = contents.__getitem__
        self.history = []
        self.registry.removal_releases.return_value = deployments
        self.registry.installation_intervals.return_value = self.history
        self.registry.preceding_installations.return_value = []
        layouts = {old: "sample_1_0_0", release: "sample_2_0_0"}
        self.registry.removal_layout.side_effect = lambda identity: tuple(relation(h, layouts[identity]) for h in (True, False))
        self.start = start
        self.author = str(uuid4())
        self.interval(old, "installing", "RequestInstallAction")
        self.interval(old, "enabled", "DeployAndInstallAction")
        self.interval(release, "enabled", "ControlledHandoverAction")
        self.machine = EventMachine().machine
        self.counts = {("sample_1_0_0", "items_versions"): 2501, ("sample_1_0_0", "items"): 1, ("sample_2_0_0", "items"): 6}
        self.registry.has_removal_rows.side_effect = lambda org, t: bool(self.counts.get((t.namespace, t.id)))
        self.registry.delete_removal_rows.side_effect = self.delete
        self.registry.lock_removal.return_value = self.start + timedelta(days=1)

    def interval(self, release, state, operation, *, author=None):
        at = self.start + timedelta(hours=len(self.history))
        identity = self.target
        if self.history:
            self.history[-1] = self.history[-1].model_copy(update={"valid_to_at": at})
        self.history.append(OrganizationPluginCoreEntity.partial(
            id=str(identity.installation), organization_id=str(identity.organization), plugin_id=str(identity.plugin),
            plugin_version_id=str(release), state=OrganizationPluginLifecycle(state), valid_from_at=at, valid_to_at=None,
            created_at=self.start, updated_at=at if self.history else None, operation=operation,
            author=AssociationOne(id=author) if author else None,
        ))
        self.registry.removal_installation.return_value = self.history[-1]
        return at

    async def accept(self):
        target = self.target
        plan = await self.machine.run(INSTALLER, InspectRemovalScopeAction(), InspectRemovalScopeParams(
            organization=target.organization, installation=target.installation, release=target.release,
            operation_id=uuid4(),
        ), self.connections)
        assert plan.verified
        at = self.interval(target.release, "removing", "RemovePluginAction", author=self.author)
        self.registry.removal_scopes.return_value = [PluginRemovalScopeCoreEntity(
            id=uuid4(), organization_id=target.organization, installation=AssociationOne(id=str(target.installation)),
            plugin_version=AssociationOne(id=str(item.release)), wheel_digest=item.wheel_digest,
            layout_digest=item.layout_digest, created_at=at, updated_at=None,
        ) for item in plan.releases]

    async def delete(self, organization, table, limit):
        assert self.registry.lock_removal.await_count and organization == self.target.organization
        key = (table.namespace, table.id)
        count = min(limit, self.counts[key])
        self.counts[key] -= count
        return count

    @asynccontextmanager
    async def transaction(self):
        before = self.counts.copy()
        try:
            yield
        except BaseException:
            self.counts = before
            raise

    async def batch(self, limit=1000):
        async with self.transaction():
            result = await self.machine.run(INSTALLER, RemovePluginBatchAction(), RemovePluginBatchParams(
                target=self.target, limit=limit,
            ), self.connections)
            return result.deleted


@pytest.mark.parametrize(("journal", "grant", "verified"), [
    (True, True, True), (True, False, False), (False, True, False), (False, False, True),
])
async def test_removal_requires_the_installation_action_for_the_reviewed_passport(journal, grant, verified):
    from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

    case = Accepted(JOURNAL_ID if journal else "org.sample")
    if grant:
        case.history[0] = case.history[0].model_copy(update={"operation": "GrantJournalAction"})
    target = case.target
    plan = await case.machine.run(INSTALLER, InspectRemovalScopeAction(), InspectRemovalScopeParams(
        organization=target.organization, installation=target.installation, release=target.release,
        operation_id=uuid4(),
    ), case.connections)
    assert plan.verified is verified


@pytest.fixture
async def accepted():
    case = Accepted()
    await case.accept()
    return case


async def test_batch_is_bounded_to_one_table_and_restarts_from_committed_rows(accepted):
    original = accepted.counts.copy()
    async with accepted.transaction():
        with pytest.raises(RuntimeError, match="lost"):
            async with accepted.transaction():
                assert await accepted.batch() == 1000
                raise RuntimeError("lost")
        assert accepted.counts == original
    assert [await accepted.batch() for _ in range(4)] == [1000, 1000, 501, 1]
    assert [await accepted.batch(4) for _ in range(3)] == [4, 2, 0]
    assert not any(accepted.counts.values())
    assert accepted.history[-1].state.current_state == "removing"
    assert accepted.registry.delete_removal_rows.await_count == 7


@pytest.mark.parametrize("fault", ["scope", "digest", "time", "layout", "installation", "state", "operation"])
async def test_batch_stops_on_stale_or_incomplete_evidence(accepted, fault):
    store = accepted.registry
    scopes = store.removal_scopes.return_value
    if fault == "scope":
        scopes.pop()
    elif fault == "digest":
        scopes[0] = scopes[0].model_copy(update={"wheel_digest": "9" * 64})
    elif fault == "time":
        scopes[0] = scopes[0].model_copy(update={"created_at": accepted.start})
    elif fault == "layout":
        store.removal_layout.side_effect = None
        store.removal_layout.return_value = (relation(False),)
    elif fault == "installation":
        store.removal_installation.return_value = accepted.history[-1].model_copy(update={"id": str(uuid4())})
    elif fault == "state":
        accepted.interval(accepted.target.release, "removed", "CompletePluginRemovalAction")
    else:
        accepted.history[-1] = accepted.history[-1].model_copy(update={"operation": "other"})
    with pytest.raises((ValueError, HandleError)):
        await accepted.batch()
    store.delete_removal_rows.assert_not_called()


def test_selection_and_delete_use_the_full_composite_history_key_and_the_tenant_twice():
    table = relation(True).model_copy(update={
        "namespace": "sample_1_0_0", "primary_key": ("organization_id", "id", "part", "valid_from_at"),
    })
    sql = PluginRegistryStorage.removal_batch_sql(table)
    assert '"sample_1_0_0"."items_versions"' in sql
    assert sql.count("organization_id=$1") == 2 and "LIMIT $2" in sql
    for field in ("organization_id", "id", "part", "valid_from_at"):
        assert f't."{field}"=k."{field}"' in sql
    assert "OFFSET" not in sql and "ctid" not in sql
