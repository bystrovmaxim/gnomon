"""One selected release per organization, with direct connections and separate attachment checks."""

from dataclasses import replace

import pytest
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    ConnectionParams,
    Dependency,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.tree_builder import nodes_of

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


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
