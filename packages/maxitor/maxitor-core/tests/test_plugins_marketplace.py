# packages/maxitor/maxitor-core/tests/test_plugins_marketplace.py
"""The operator fills the marketplace: a public version waits in draft under a plugin of no owner; only PyPI or a
wheel kept in the store is taken."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from maxitor.core.plugins.actions.add_marketplace_version_action import AddMarketplaceVersionAction, AddVersionParams
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.deploy_storage import DEPLOY_CONNECTION_KEY, DeployStorage

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests import test_plugins_page
from tests.recording_database import recording_pool
from tests.test_plugins_page import NOTES, act, org_id, page

world = test_plugins_page.world

SHA = "a" * 64
INSTALLER = Context(user=UserInfo(user_id="plugin-installer", roles=(InstallerRole,)))


async def _run(purl: str) -> tuple[Any, list[tuple[str, tuple[Any, ...]]]]:
    pool, connection = recording_pool(lambda q, p: None)
    storage = DeployStorage(pool=pool)
    await storage.open()
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    try:
        result = await machine.run(
            INSTALLER,
            AddMarketplaceVersionAction(),
            AddVersionParams(purl=purl, sha256=SHA),
            {DEPLOY_CONNECTION_KEY: storage},
        )
    finally:
        await storage.close()
    return result, connection.statements


async def test_a_public_version_waits_under_a_plugin_of_no_owner() -> None:
    result, statements = await _run("pkg:pypi/maxitor-notes@0.4.0")
    plugin = next(p for q, p in statements if q.startswith("INSERT INTO plugin ("))
    version = next(p for q, p in statements if q.startswith("INSERT INTO plugin_version ("))
    assert plugin[1] == f"pending.{result.version_id}" and plugin[5] is None  # no owner: public
    assert version[2:7] == ("0.4.0", "pkg:pypi/maxitor-notes@0.4.0", SHA, None, "draft")


@pytest.mark.parametrize("purl", ["pkg:github/acme/n@v1?file=n.whl", "pkg:npm/n@1.0.0", "pkg:pypi/n"])
async def test_only_pypi_or_a_kept_wheel_is_taken(purl: str) -> None:
    with pytest.raises(ValueError):
        await _run(purl)


@pytest.mark.parametrize(
    ("inventory", "kind", "name"),
    [
        ({"probe": "1.1.0", "probe_aux": "2.1.0"}, None, None),
        ({"probe": "1.1.0"}, "extension_missing", "probe_aux"),
        ({"probe": "2.0.0", "probe_aux": "2.1.0"}, "extension_range", "probe"),
    ],
)
def test_request_agrees_with_sdk_for_both_extensions(world, inventory, kind, name):
    site = world
    store = site.plugins
    store.requirements[store.tables["plugin_version"][0]["id"]] = [("probe", ">=1.0,<2"), ("probe_aux", ">=2.0,<3")]
    store.active = inventory.copy()
    store.pending = inventory.copy()
    notes = page(site)["marketplace"][1]
    assert notes["passport_id"] == NOTES and not notes["dependencies"]
    assert len(notes["extension_requirements"]) == 2
    status, body = act(site, NOTES, "install")
    if kind:
        assert status == 409 and body["error"] == kind and body["extension"] == name
        assert body["range"] == (">=1.0,<2" if name == "probe" else ">=2.0,<3")
        assert body["installed_version"] == inventory.get(name)
        assert store.tables["organization_plugin"] == []
    else:
        assert status == 200 and len(store.tables["organization_plugin"]) == 1
        assert page(site)["installed"][0]["extension_requirements"] == notes["extension_requirements"]
    assert store.guards == 1 and store.active == store.pending == inventory
    assert store.tables["plugin_dependency"] and all(
        d["passport_id"] != "probe" for d in store.tables["plugin_dependency"]
    )


@pytest.mark.parametrize(("verb", "initial"), [("install", None), ("retry", "failed"), ("enable", "disabled")])
@pytest.mark.parametrize(
    ("active", "selected", "error"),
    [
        (None, "1.1.0", "extension_missing"),
        ("1.0.0", "1.1.0", None),
        ("1.1.0", "1.2.0", None),
        ("2.0.0", "1.1.0", "extension_range"),
        ("1.1.0", "2.0.0", "extension_range"),
        ("1.1.0", None, "extension_missing"),
    ],
)
def test_lifecycle_rechecks_both_inventories(world, verb, initial, active, selected, error):
    site = world
    store = site.plugins
    if initial:
        assert act(site, NOTES, "install")[0] == 200
        store.set_state(org_id(site), NOTES, initial, reason="keep this failure")
    version = store.tables["plugin_version"][0]["id"]
    store.requirements[version] = [("probe", ">=1.0,<2")]
    store.active = {"probe": active} if active else {}
    store.pending = {"probe": selected} if selected else None
    before = deepcopy(store.tables)
    status, body = act(site, NOTES, verb)
    if error:
        assert status == 409 and body["error"] == error and body["extension"] == "probe"
        assert body["range"] == ">=1.0,<2" and store.tables == before
        if active == "1.1.0":
            assert body["inventory"] == "selected" and body["retryable"]
    else:
        assert status == 200 and body["state"] == ("enabled" if verb == "enable" else "installing")


def test_incomplete_selection_refuses_a_write_without_inventing_a_requirement(world):
    world.plugins.active = {"probe": "1.1.0"}
    status, body = act(world, NOTES, "install")
    assert status == 409 and body["inventory"] == "selected" and body["range"] is None
    assert not world.plugins.tables["organization_plugin"]


def test_authority_is_rechecked_under_the_organization_lock(world, monkeypatch):
    store = world.plugins
    original = store.organization_lock

    async def revoke(organization_id):
        assert store.guards == 1
        changed = await original(organization_id)
        world.storage.tables['"user"'][0]["is_admin"] = False
        return changed

    monkeypatch.setattr(store, "organization_lock", revoke)
    assert act(world, NOTES, "install")[0] == 404
    assert not store.tables["organization_plugin"] and not store.reads


def test_extension_never_creates_a_disable_dependency_or_setup_route(world):
    store = world.plugins
    store.active = store.pending = {"probe": "1.1.0"}
    store.requirements[store.tables["plugin_version"][0]["id"]] = [("probe", ">=1,<2")]
    store.offer("io.example.probe", "probe", "Unrelated plugin")
    for passport in (NOTES, "io.example.probe"):
        assert act(world, passport, "install")[0] == 200
        store.set_state(org_id(world), passport, "enabled")
    assert act(world, "io.example.probe", "disable")[0] == 200
    assert world.client.post("/api/v1/extensions/setup", json={"extension": "probe"}).status_code == 404
    assert store.active == store.pending == {"probe": "1.1.0"}
