"""One selected release per organization, with direct connections and separate attachment checks."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.confirm_event_access_action import ConfirmEventAccessAction, EventAccessParams
from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    ConnectionParams,
    Dependency,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.tree_builder import nodes_of
from maxitor.core.roles import ROLE_REGISTRY, AccountRole, EventWriterRole

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.recording_database import recording_pool
from tests.test_event_admission import WRITER, _observer, _registry, writer


def item(name, *needs, **changes):
    return replace(
        Selection(
            organization="one",
            passport_id=f"test.{name}",
            name=name,
            version_id=name,
            version="1.0.0",
            state="enabled",
            needs=needs,
        ),
        **changes,
    )


def edge(name, optional=True):
    return Dependency(f"test.{name}", ">=1,<2", name if optional else None)


async def decide(*items, candidate=None, queue=False):
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    return await machine.run(
        Context(user=UserInfo(user_id="installer", roles=(InstallerRole,))),
        ResolvePluginConnectionsAction(),
        ConnectionParams(organization="one", selections=items, candidate=candidate, queue=queue),
        {},
    )


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({}, "connected"),
        ({"name": "wrong"}, "identity"),
        ({"passport_id": "other.b"}, "identity"),
        ({"organization": "two"}, "missing"),
        ({"version": "2.0.0"}, "version"),
        ({"approved": False}, "approval"),
        ({"compatible": False}, "incompatible"),
        ({"state": "disabled"}, "disabled"),
        *[({"state": s}, "missing") for s in ("installing", "failed", "removed", "removing")],
    ],
)
async def test_both_orders_and_other_organizations(changes, reason):
    a, b, c = item("a", edge("b"), edge("c")), replace(item("b"), **changes), item("c")
    for result in [await decide(a, b, c), await decide(c, b, candidate=a), await decide(a, c, candidate=b)]:
        assert not result.blocked and not result.cycle
        assert [(e.provider, e.reason) for e in result.connections] == [("test.b", reason), ("test.c", "connected")]


async def test_only_queue_tolerates_disabled_required_provider():
    a, b = item("a", edge("b", False)), item("b", state="disabled")
    assert not (await decide(b, candidate=a, queue=True)).blocked
    assert (await decide(b, candidate=a)).blocked == ("test.b",)
    assert (await decide(candidate=a, queue=True)).blocked == ("test.b",)
    assert (await decide(replace(b, version="2.0.0"), candidate=a, queue=True)).blocked == ("test.b",)


async def test_closed_stable_cycles_require_every_link_and_ignore_attachment_status():
    a = item("a", edge("b"), nodes=tuple(nodes_of("a", {"nodes": [{"id": "x", "attach": "b:absent"}]})))
    b, c = item("b", edge("c", False)), item("c", edge("a"))
    assert (await decide(a, candidate=item("b", edge("a")))).cycle == ("test.a", "test.b", "test.a")
    for result in (await decide(c, a, b), await decide(b, a, candidate=c)):
        assert result.cycle == ("test.a", "test.b", "test.c", "test.a")
    for inactive in (replace(c, approved=False), replace(c, state="disabled"), replace(c, version="2.1.0")):
        assert not (await decide(a, b, inactive)).cycle


async def test_attachment_keys_siblings_and_descendants_are_independent_of_api():
    a = item(
        "a",
        edge("b"),
        nodes=tuple(
            nodes_of(
                "a",
                {
                    "nodes": [
                        {"id": "home", "page": "/home"},
                        {"id": "ok", "attach": "b:items", "page": "/items/{item_id}"},
                        {"id": "bad", "attach": "b:items", "page": "/other/{missing}"},
                        {"id": "below", "attach": "a:bad", "page": "/child"},
                        {"id": "absent", "attach": "b:absent"},
                    ]
                },
            )
        ),
    )
    b = item(
        "b", nodes=tuple(nodes_of("b", {"nodes": [{"id": "items", "each": {"source": "items", "key": "item_id"}}]}))
    )
    result = await decide(a, b)
    assert result.connections[0].reason == "connected"
    assert set(result.unavailable) == {"a:bad", "a:below", "a:absent"}
    assert {n.full_name: n.scope for n in result.visible if n.owner == "a"} == {"a:home": (), "a:ok": ("item_id",)}
    assert {n.full_name for n in (await decide(a)).visible if n.owner == "a"} == {"a:home"}


async def test_foreign_release_never_supplies_an_api_or_an_attachment_in_either_direction():
    consumer = item(
        "a",
        edge("b"),
        nodes=tuple(
            nodes_of(
                "a",
                {"nodes": [{"id": "home", "page": "/home"}, {"id": "card", "attach": "b:items", "page": "/summary"}]},
            )
        ),
    )
    provider = item("b", nodes=tuple(nodes_of("b", {"nodes": [{"id": "items", "page": "/items"}]})))
    for local, foreign in (("one", "two"), ("two", "one")):
        result = await decide(replace(consumer, organization=local), replace(provider, organization=foreign))
        assert not any(edge.reason == "connected" for edge in result.connections)
        assert "a:card" not in {n.full_name for n in result.visible}
    selected = await decide(consumer, provider)
    assert selected.connections[0].reason == "connected"
    assert "a:card" in {n.full_name for n in selected.visible}


async def test_a_required_plugin_with_the_same_short_name_cannot_steal_an_optional_attachment():
    a = item(
        "a",
        edge("b"),
        edge("c", False),
        nodes=tuple(nodes_of("a", {"nodes": [{"id": "card", "attach": "b:items", "page": "/summary"}]})),
    )
    imposter = replace(item("c"), name="b", nodes=tuple(nodes_of("b", {"nodes": [{"id": "items", "page": "/items"}]})))
    result = await decide(imposter, candidate=a)
    assert result.unavailable == {"a:card": "provider"}
    assert [(e.provider, e.reason) for e in result.connections] == [("test.b", "identity"), ("test.c", "connected")]


class EventRegistry:
    """Drive both actions through the real wrapper, entity mapper and AOA role checks."""

    def __init__(self):
        self.organization, self.subscriber, self.provider = uuid4(), uuid4(), uuid4()
        self.at = datetime(2026, 6, 10, 10, tzinfo=UTC)
        self.source = self.installed(self.provider, writer())
        self.consumer = self.installed(self.subscriber, _observer(optional=True))
        self.rows = [self.consumer, self.source]
        self.periods = []
        self.grant = None
        pool, self.db = recording_pool(self.answer)
        self.store = PluginRegistryStorage(pool=pool)
        self.machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())

    def installed(self, installation, data):
        return dict(
            _registry(data, str(uuid4())),
            installation=str(installation),
            organization_id=str(self.organization),
            installation_state="enabled",
            release_state="active",
        )

    def answer(self, sql, args):
        if "AS declarations" in sql:
            assert args[0] == self.organization
            return self.rows
        if "clock_timestamp()" in sql:
            return self.at
        if "FROM plugin_event_periods" in sql:
            return self.periods if args[0] == self.organization else []
        if "FROM organization_journal_grants" in sql:
            if self.grant and "JOIN organization_plugin" in sql:
                return {
                    **self.grant,
                    "organization_plugin_id": self.grant["installation"],
                    "plugin_version_id": self.grant["release"],
                }
            return self.grant
        return None

    def existing(self):
        row = dict(
            id=uuid4(),
            organization_id=self.organization,
            subscriber=str(self.subscriber),
            provider=str(self.provider),
            event_name="ItemAddedEvent",
            channel_code="business",
            level_code="info",
            full_input=False,
            started_at=self.at,
            created_at=self.at,
            ended_at=None,
            revoked_at=None,
            reconciled_at=None,
            updated_at=None,
        )
        self.periods = [row]
        self.at += timedelta(minutes=10)
        return row

    async def run(self, role, action, params):
        context = Context(user=UserInfo(user_id="test", roles=(role,)))
        owner = self.store
        wrapped = PluginRegistryStorageWrapper(PluginRegistryStorageWrapper(owner))
        registry = owner if isinstance(action, ConfirmEventAccessAction) else wrapped
        return await self.machine.run(context, action, params, {REGISTRY: registry})

    async def resolve(self, **scope):
        return await self.run(
            CoreExtensionRole,
            ResolveEventSubscriptionsAction(),
            EventSubscriptionsParams(organization=self.organization, **scope),
        )

    async def apply(self):
        async with self.store.transaction():
            await self.store.deployment_guard(organization=str(self.organization))
            return await self.run(
                InstallerRole,
                ApplyEventPeriodsAction(),
                ApplyEventPeriodsParams(organization=self.organization, changed_at=self.at),
            )


@pytest.fixture
async def registry():
    evidence = EventRegistry()
    await evidence.store.open()
    try:
        yield evidence
    finally:
        await evidence.store.close()


async def test_exact_optional_release_and_whole_rule_in_both_directions(registry):
    declarations = json.loads(registry.consumer["declarations"])
    (first,) = declarations["rules"]
    declarations["rules"].append(
        {
            **first,
            "id": str(uuid4()),
            "ordinal": 1,
            "events": ["ItemAddedEvent", "ItemRenamedEvent"],
            "name_ids": [str(uuid4()), str(uuid4())],
        }
    )
    registry.consumer["declarations"] = json.dumps(declarations)
    for scope in (dict(writer=WRITER), dict(subscriber=registry.subscriber)):
        connected, grouped = (await registry.resolve(**scope)).rules
        assert (connected.ordinal, connected.reason, connected.release) == (
            0,
            "connected",
            registry.consumer["version_id"],
        )
        assert (connected.provider_release, connected.digest) == (
            registry.source["version_id"],
            registry.source["sha256"],
        )
        (match,) = connected.matches
        assert (match.event_name, match.provider, match.period_id) == ("ItemAddedEvent", registry.provider, None)
        assert grouped.ordinal == 1 and grouped.reason == "incompatible" and "ItemRenamedEvent" in grouped.detail
        assert not grouped.matches
        registry.rows.reverse()
    registry.source.update(registry.installed(registry.provider, writer(wire="integer", release="0.5.0")))
    first, second = (await registry.resolve()).rules
    assert not first.matches and not second.matches and "fields.title" in first.detail
    assert not any("INSERT INTO" in q or "UPDATE " in q for q in registry.db.queries())


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"name": "other"}, "identity"),
        ({"version": "3.0.0"}, "version"),
        ({"installation_state": "disabled"}, "disabled"),
        ({"release_state": "withdrawn"}, "incompatible"),
        (None, "missing"),
    ],
)
async def test_ineligible_writer_cannot_supply_a_match(registry, change, reason):
    registry.existing()
    if change is None:
        registry.rows.remove(registry.source)
    else:
        registry.source.update(change)
    (decision,) = (await registry.resolve(writer=WRITER)).rules
    assert decision.reason == reason and not decision.matches


async def test_approval_is_bound_to_both_installation_and_wheel(registry):
    data = json.loads(registry.source["declarations"])
    data["journal"] = dict(id=str(uuid4()), scope="organization", receiver="/journal", schema="{}")
    registry.source["declarations"] = json.dumps(data)
    registry.grant = dict(
        id=uuid4(),
        organization_id=registry.organization,
        installation=str(registry.provider),
        release=registry.source["version_id"],
        wheel_digest=registry.source["sha256"],
        generation=uuid4(),
        started_at=registry.at,
        ended_at=None,
    )
    assert (await registry.resolve()).rules[0].reason == "connected"
    for key in ("release", "installation", "wheel_digest"):
        value = registry.grant[key]
        registry.grant[key] = str(uuid4())
        assert (await registry.resolve()).rules[0].reason == "approval"
        registry.grant[key] = value


async def test_planned_change_retains_overlap_closes_only_a_gap_and_allocates_a_successor(registry):
    old = registry.existing()
    registry.source.update(registry.installed(registry.provider, writer(release="0.5.0")))
    (match,) = (await registry.resolve()).rules[0].matches
    assert match.period_id == old["id"] and match.started_at == old["started_at"]
    retained = await registry.apply()
    assert not retained.opened and not retained.closed
    registry.source["installation_state"] = "disabled"
    ended = await registry.apply()
    assert ended.closed == (old["id"],) and not ended.opened
    old.update(ended_at=registry.at, updated_at=registry.at)
    registry.at += timedelta(minutes=10)
    registry.source["installation_state"] = "enabled"
    new = await registry.apply()
    assert len(new.opened) == 1 and new.opened[0] != old["id"] and not new.closed


@pytest.mark.parametrize("role", [InstallerRole, CoreExtensionRole, EventWriterRole, AccountRole])
async def test_only_trusted_core_may_confirm_a_loss_or_grant(registry, role):
    assert EventAuthorityRole not in ROLE_REGISTRY.values() and EventAuthorityRole.name not in ROLE_REGISTRY
    old = registry.existing()
    (match,) = (await registry.resolve()).rules[0].matches
    for grant in (True, False):
        with pytest.raises(AccessDenied):
            await registry.run(
                role,
                ConfirmEventAccessAction(),
                EventAccessParams(
                    organization=registry.organization,
                    scope=match.scope,
                    period_id=old["id"],
                    grant=grant,
                ),
            )
    assert "BEGIN" not in registry.db.queries()


async def test_revocation_survives_recomputation_and_only_the_latest_exact_grant_restores(registry):
    old = registry.existing()
    (match,) = (await registry.resolve()).rules[0].matches
    request = EventAccessParams(organization=registry.organization, scope=match.scope, period_id=old["id"], grant=False)

    async def confirm(**updates):
        return await registry.run(EventAuthorityRole, ConfirmEventAccessAction(), request.model_copy(update=updates))

    for changed in (
        dict(subscriber=uuid4()),
        dict(provider=uuid4()),
        dict(event_name="ItemRenamedEvent"),
        dict(channel="audit"),
        dict(level="error"),
        dict(full_input=True),
    ):
        assert not (await confirm(scope=replace(match.scope, **changed))).changed
    assert not (await confirm(organization=uuid4())).changed
    assert not (await confirm(period_id=uuid4())).changed
    assert (await confirm()).changed
    assert sum("UPDATE plugin_event_periods" in q and "revoked_at" in q for q in registry.db.queries()) == 1
    old.update(ended_at=registry.at, revoked_at=registry.at, updated_at=registry.at)
    registry.at += timedelta(minutes=10)
    assert not (await confirm()).changed
    (revoked,) = (await registry.resolve()).rules
    assert revoked.reason == "revoked" and not revoked.matches
    assert not (await registry.apply()).opened
    assert not (await confirm(grant=True, period_id=uuid4())).changed
    registry.source["installation_state"] = "disabled"
    assert not (await confirm(grant=True)).changed
    registry.source["installation_state"] = "enabled"
    successor = await confirm(grant=True)
    assert successor.changed and successor.period_id not in (None, old["id"])
    new = registry.existing()
    new["id"] = successor.period_id
    assert not (await confirm(grant=True)).changed
    assert not (await confirm()).changed
    assert sum("INSERT INTO plugin_event_periods" in q for q in registry.db.queries()) == 1


async def test_missing_optional_attachment_does_not_suppress_an_eligible_public_event(registry):
    missing = tuple(nodes_of("observer", {"nodes": [{"id": "card", "attach": "notes:absent"}]}))
    observer = item(
        "observer", Dependency(WRITER, ">=0.4,<2", "notes"), nodes=missing, passport_id=registry.consumer["passport_id"]
    )
    direct = await decide(observer, item("notes", passport_id=WRITER, version=registry.source["version"]))
    assert direct.unavailable == {"observer:card": "target"}
    period = registry.existing()
    (rule,) = (await registry.resolve(writer=WRITER, subscriber=registry.subscriber)).rules
    assert rule.reason == direct.connections[0].reason == "connected"
    assert rule.matches[0].period_id == period["id"]
