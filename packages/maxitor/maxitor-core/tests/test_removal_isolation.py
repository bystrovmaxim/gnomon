"""Old links, callers and deliveries cannot follow the passport into a new installation."""

import pytest
from maxitor.core.plugins.plugin_tokens import PluginTokensController

from tests import optional_fixture as f
from tests.test_optional_isolation import link, page, tree
from tests.test_optional_isolation import restricted as restricted
from tests.test_presence import ORIGIN, attach, join


@pytest.mark.parametrize("departing", ["board", "catalog"])
def test_object_link_cannot_resolve_a_reused_item_after_reinstallation(restricted, departing):
    """Both the page and the ancestor that supplied its item belong to the saved link."""
    from uuid import uuid4

    world, entries, pages, _ = restricted
    original = f.selected(world, departing)
    saved = {departing: original["id"]}
    path = "/board/summary/201"
    routes = (
        ("member-page", {"destination": path}),
        ("pass", {"plugin": "board", "kind": "frontend", "page": path}),
    )

    def visit(endpoint, route, **bindings):
        return world.client.post(f.BASE + endpoint, json={"organization": "atlas", **route, **bindings})

    assert link(world, "board", "/summary/201").is_success
    assert page(world, "board", "/summary/201").is_success
    other = tree(world, "other")
    for state in ("disabled", "removing", "removed"):
        original["state"] = state
        assert departing not in tree(world)["owners"]
        assert not any(n["name"] == "board:summary" for n in tree(world)["tree"])
        for endpoint, route in routes:
            assert visit(endpoint, route).status_code == 404
        assert tree(world, "other") == other
        assert page(world, "board", "/summary/202", "other").is_success

    # Keep the original row, process, release, address and business key.
    replacement = dict(original, id=str(uuid4()), state="enabled")
    world.plugins.tables["organization_plugin"].append(replacement)
    entries["atlas"]["201"] = "Replacement"
    current = {departing: replacement["id"]}
    assert page(world, departing, "").is_success
    assert link(world, departing, "").is_success
    assert any(n["owner"] == departing and n["installation_id"] == replacement["id"] for n in tree(world)["tree"])
    for endpoint, route in routes:
        before = list(pages)
        for previous in ({}, {"installations": saved}, {"installations": {"board" if departing == "catalog" else "catalog": replacement["id"]}}):
            denied = visit(endpoint, route, **previous)
            assert denied.status_code == 404 and denied.json() == {"error": "not_found"}
        assert pages == before
        assert visit(endpoint, route, installations=current).is_success
    assert tree(world, "other") == other

    verify_follow_binding(world, path, departing, original, replacement)


def verify_follow_binding(world, path, departing, original, replacement):
    from tests.test_follow import report

    with world.client, world.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as ws:
        binding = join(world, "atlas")
        attach(ws, binding)
        assert not report(ws, path, f"_installation_{departing}={original['id']}")["readable"]
        query = f"_installation_{departing}={replacement['id']}"
        assert report(ws, path, query + "&_private=ignored", view=2)["readable"]
        assert world.presence.tabs[binding].query == query


def test_previously_issued_direct_tab_and_service_credentials_never_follow_the_passport(restricted):
    from uuid import uuid4

    from tests.reference_gateway_fixture import service
    from tests.test_plugin_availability import ask

    world, _, _, _ = restricted
    tab = join(world, f.ORG)
    row = f.selected(world, "board")
    api = {"plugin": "board", "organization": "atlas", "kind": "backend", "tab": tab, "tab_revision": 0}
    original = f.issued(world, tab=tab, tab_revision=0)
    backend = service(world)
    delegated = f.exchange(world, original).json()["token"]
    other = world.client.post(f.BASE + "pass", json={**api, "organization": "other", "tab": None}).json()["token"]

    def write(token, audience="org.board"):
        return world.client.post("/api/v1/presence/plugin-write", json={
            "token": token, "organization": "atlas", "audience": audience,
        })

    assert write(original).is_success and write(delegated, "org.catalog").is_success
    for state in ("disabled", "removing", "removed", "reinstalled"):
        if state == "reinstalled":
            fresh = dict(row, state="enabled", id=str(uuid4()))
            world.plugins.tables["organization_plugin"].append(fresh)
        else:
            row["state"] = state
        assert not write(original).is_success
        assert not write(delegated, "org.catalog").is_success
        assert world.client.post(f.BASE + "pass", json=api).status_code == 404
        assert not f.replay(world, delegated).is_success
        for stale in (original, backend):
            assert not ask(world, stale).is_success
            assert not f.exchange(world, stale).is_success
        assert ask(world, other, organization="other").json()["available"]
        assert page(world, "catalog", "").is_success
    current = f.issued(world, tab=tab, tab_revision=0, installations={"board": fresh["id"]})
    assert write(current).is_success and ask(world, service(world)).is_success


async def test_delivery_binds_recipient_and_ends_the_original_queue_during_removal():
    from datetime import UTC, datetime, timedelta
    from hashlib import sha256
    from importlib.metadata import version
    from uuid import uuid4

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from maxitor.core.actions.delivery_token_action import DeliveryTokenAction, DeliveryTokenParams
    from maxitor.core.event_writer_auth import EventWriter
    from maxitor.core.extension_api.delivery import TargetParams
    from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
    from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY
    from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
    from maxitor.core.roles import EventWriterRole
    from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    from aoa.action_machine.context import Context
    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.recording_database import recording_pool

    org, release, grant = uuid4(), uuid4(), uuid4()
    installation = uuid4()
    since = datetime(2026, 1, 1, tzinfo=UTC)
    generation, digest = "a" * 32, "b" * 64
    signer = PluginTokensController(Ed25519PrivateKey.generate())
    intake = EventIntakeController({"worker": digest})
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    target = TargetParams(
        organization=org, subscriber=JOURNAL_ID, since=since, grant=grant, writer="core", event="Added",
        channel="business", level="info", kind="journal", written_at=since,
    )
    caller = Context(user=EventWriter(
        user_id="core", roles=(EventWriterRole,), release=version("maxitor"), process="worker",
        credential_tag=sha256(digest.encode()).hexdigest(),
    ))
    live = [dict(
        organization_id=str(org), code="atlas", id=installation, plugin_id=str(uuid4()), passport_id=JOURNAL_ID,
        release=str(release), since=since, subscriber=False, optional=False, required_since=None,
        grant_id=uuid4(), generation=grant, started_at=since,
    )]

    def answer(sql, args):
        if "FROM event_service_keys" in sql:
            return dict(id=uuid4(), process_name="worker", key_hash=digest, revoked_at=None)
        if "FROM organization WHERE" in sql:
            assert args == (str(org),)
            return dict(id=str(org), code="atlas")
        if "WITH RECURSIVE periods" in sql:
            assert args == (org, "core", JOURNAL_ID)
            return live
        if "JOIN plugin_process" in sql:
            assert args == (org, str(release))
            return dict(id=str(uuid4()), address="http://127.0.0.1:8801", owner="owner",
                        name="event_log", passport_id=JOURNAL_ID)
        if "FROM plugin_event_periods" in sql:
            return []
        raise AssertionError(sql)

    pool, _ = recording_pool(answer)
    store = PluginsStorage(pool=pool)

    async def resolve(message):
        await store.open()
        try:
            return await machine.run(
                caller, DeliveryTokenAction(), DeliveryTokenParams(generation=generation, target=message),
                {INTAKE: intake, PLUGINS_CONNECTION_KEY: store, PLUGIN_TOKENS_CONNECTION_KEY: signer},
            )
        finally:
            await store.close()

    with intake.connected(resolve, generation=generation, recheck=lambda: None):
        result = await resolve(target)
        assert result.status == "ready" and result.token
        claims = signer.read(result.token)
        assert claims["generation"] == generation and claims["grant"] == str(grant)
        assert InstallationAuthority.from_claims(claims) == InstallationAuthority(
            organization_id=org, installation_id=installation, release=release, enabled_since=since,
        )
        old = live.pop()
        for state in ("removing", "reinstalled"):
            if state == "reinstalled":
                # Keep the release and grant unchanged to isolate the original subscriber period.
                live.append(dict(old, id=uuid4(), since=since + timedelta(seconds=1)))
            for settlement in (False, True):
                ended = await resolve(target.model_copy(update={"settlement": settlement}))
                assert ended.status == "ended" and not ended.token
