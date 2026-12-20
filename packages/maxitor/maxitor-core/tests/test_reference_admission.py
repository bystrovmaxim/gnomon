"""Check one immutable release at review and resolve its direct uses against each organization separately."""

from uuid import uuid4

import pytest
from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.reference_admission_checks import (
    assert_calendar_installation,
    assert_connected_details,
    assert_declaration,
    assert_one_release_lookup,
    assert_publication_lock,
    assert_schema_mapping,
)
from tests.reference_admission_fixtures import (
    add_consumers,
    change_inactive_consumer_period,
    deployed_site,
    owner_snapshot,
    peer_approvals,
    publication,
    reference_wheel,
    selection_cases,
)
from tests.reference_admission_fixtures import switching_registry as switching_registry
from tests.test_optional_connections import decide
from tests.test_plugins_check import CATALOG, INSTALLER, World


async def test_review_keeps_both_declarations_and_history_with_the_exact_release(tmp_path):
    world = World(tmp_path, data=reference_wheel())
    assert await world.run() == "active"
    queries = world.connection.queries()
    assert not any("p.passport_id = ANY(" in query for query in queries)
    for kind, fields in (
        ("target", {"target_type": "note"}),
        ("use", {"owner_passport_id": CATALOG["id"], "target_type": "item", "source_type": "note",
                 "relation": "attachment"}),
    ):
        assert_declaration(world.connection, kind, fields)
    assert not any(q.startswith(("UPDATE plugin_reference_", "DELETE FROM plugin_reference_")) for q in queries)


@pytest.mark.parametrize("evidence", ["visible", "absent", "unrelated", "digest", "missing_wheel"])
async def test_optional_owner_distribution_checked_on_publication(tmp_path, evidence):
    """The direct dependency has no pip locator. Only a visible reviewed wheel proves the package name."""
    world = publication(tmp_path, evidence)
    outcome = await world.run()
    expected = "active" if evidence in ("absent", "unrelated") else "rejected"
    assert outcome == expected
    assert_publication_lock(world, evidence, outcome)


@pytest.mark.parametrize("change", [{"owner": "catalog"}, {"owner": "org.other.product"}, {"requirement": ">=2.3,<3"}])
async def test_bad_declarations_or_sdk_writes_no_registry_metadata(tmp_path, change):
    world = World(tmp_path, data=reference_wheel(**change))
    assert await world.run() == "rejected"
    assert not world.updates("plugin")
    assert not any(q.startswith(("INSERT INTO plugin_reference_", "INSERT INTO plugin_optional_dependencies "))
                   for q in world.connection.queries())


@pytest.mark.parametrize("kind", ["target", "use"])
async def test_failed_history_write_rolls_back_the_entire_review(tmp_path, monkeypatch, kind):
    world = World(tmp_path, data=reference_wheel())
    original = world.connection.execute

    async def fail(sql, *args):
        if sql.startswith(f"INSERT INTO plugin_reference_{kind}_versions "):
            raise RuntimeError("storage unavailable")
        return await original(sql, *args)

    monkeypatch.setattr(world.connection, "execute", fail)
    assert await world.run() == "rejected"
    sql = world.connection.queries()
    assert any(q.startswith(f"INSERT INTO plugin_reference_{kind}s ") for q in sql[:sql.index("ROLLBACK")])
    assert not any("active" in values for _, values in world.updates("plugin_version"))


def test_reference_models_history_and_release_constraints():
    from maxitor.core.migrate import MIGRATIONS
    from maxitor.core.plugins.entities import (
        PluginReferenceTargetCoreEntity,
        PluginReferenceUseCoreEntity,
    )
    from schema.build import compile_schema
    from schema.plugins.plugin_reference_target_versions import plugin_reference_target_versions
    from schema.plugins.plugin_reference_targets import plugin_reference_targets
    from schema.plugins.plugin_reference_use_versions import plugin_reference_use_versions
    from schema.plugins.plugin_reference_uses import plugin_reference_uses

    sql = compile_schema()["plugin_references"]
    assert sql == (MIGRATIONS / "plugins/0015_plugin_references.sql").read_text()
    for model, table, history, fields in [
        (PluginReferenceTargetCoreEntity, plugin_reference_targets, plugin_reference_target_versions,
         ["plugin_version_id", "target_type"]),
        (PluginReferenceUseCoreEntity, plugin_reference_uses, plugin_reference_use_versions,
         ["plugin_version_id", "owner_passport_id", "target_type", "source_type", "relation"]),
    ]:
        assert_schema_mapping(sql, model, table, history, fields)
    assert any(next(iter(index.columns.keys())) == "owner_passport_id" for index in plugin_reference_uses.indexes)
    assert sql.count("EXCLUDE USING gist") == 2
    assert "maxitor_plugin" not in sql and sql.count("GRANT ") == 2


@pytest.mark.parametrize("optional", [True, False])
async def test_only_current_local_connections_to_matching_types_admit_a_use(optional):
    from maxitor.core.plugins.actions.resolve_reference_uses_action import (
        ResolveReferenceUsesAction,
        ResolveReferenceUsesParams,
    )

    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    for selected, reason in selection_cases(optional):
        direct = await decide(*selected)
        result = await machine.run(
            INSTALLER, ResolveReferenceUsesAction(),
            ResolveReferenceUsesParams(organization="one", selections=selected, connections=direct.connections), {},
        )
        (decision,) = result.uses
        assert (decision.consumer, decision.owner, decision.target, decision.source, decision.relation) == (
            "test.consumer", "test.owner", "note", "task", "attachment",
        )
        assert decision.reason == reason and decision.optional is optional
        assert result.blocked == (() if optional or reason == "connected" else ("test.consumer",))


async def test_owner_replacement_checks_existing_required_consumers_before_switch(switching_registry):
    wrapper, db, selected, _, replacement = switching_registry
    organization = selected[0]["organization_id"]
    owner, consumer = (row["plugin_version_id"] for row in selected)
    await assert_one_release_lookup(wrapper, db, owner, consumer, replacement)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    for version, selection in ((owner, selected[0]), (consumer, selected[1])):
        params = ReviewChangeParams(organization=organization, installation=selection["id"], version=version, mode="switch")
        result = await machine.run(INSTALLER, ReviewPluginChangeAction(), params, {REGISTRY: wrapper})
        assert [use.reason for use in result.reference_uses] == ["connected"]
    params = ReviewChangeParams(organization=organization, installation=selected[0]["id"], version=replacement, mode="switch")
    with pytest.raises(ValueError, match=r"dependency|reference"):
        await machine.run(INSTALLER, ReviewPluginChangeAction(), params, {REGISTRY: wrapper})
    assert not any(q.startswith(("INSERT", "UPDATE", "DELETE")) for q in db.queries())


async def test_switch_requires_live_core_approval_for_the_exact_peer(switching_registry):
    wrapper, db, selected, releases, replacement = switching_registry
    organization = selected[0]["organization_id"]
    owner, consumer = (row["plugin_version_id"] for row in selected)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    params = ReviewChangeParams(organization=organization, installation=selected[1]["id"], version=consumer, mode="switch")
    releases[owner]["protected"] = str(uuid4())
    with pytest.raises(ValueError, match="dependency"):
        await machine.run(INSTALLER, ReviewPluginChangeAction(), params, {REGISTRY: wrapper})
    previous = None
    async for generation, approval in peer_approvals(selected, replacement):
        proposal = params.model_copy(update={"peer_approval": approval})
        if generation is None:
            with pytest.raises(ValueError, match="dependency"):
                await machine.run(INSTALLER, ReviewPluginChangeAction(), proposal, {REGISTRY: wrapper})
            continue
        decision = await machine.run(INSTALLER, ReviewPluginChangeAction(), proposal, {REGISTRY: wrapper})
        assert [use.reason for use in decision.reference_uses] == ["connected"]
        assert next(s for s in decision.selections if s.version_id == owner).generation == generation
        assert decision.effects != previous
        previous = decision.effects
    assert previous is not None
    assert not any(q.startswith(("INSERT", "UPDATE", "DELETE")) for q in db.queries())


@pytest.mark.parametrize("fault", ["digest", "target", "relation", "lost", "layout", None])
async def test_activation_rechecks_an_already_deployed_reference_release(tmp_path, fault):
    site = deployed_site(tmp_path, fault)
    assert await site.run() == ("failed" if fault else "enabled")
    if fault:
        assert not any("enabled" in values for sql, values in site.connection.statements
                       if sql.startswith("UPDATE organization_plugin SET"))


class TestConsumerSelection:
    """Exercise the administrator's real details, preview and confirmation paths with reviewed fixture releases."""

    @pytest.mark.parametrize("optional", [False, True])
    @pytest.mark.parametrize("owner_first", [False, True])
    def test_third_consumer_uses_an_unchanged_owner(self, optional, owner_first):
        from tests.optional_fixture import selected
        from tests.test_plugins_marketplace import _bound
        from tests.test_reference_preview import _references

        site = _references(True)
        tab = _bound(site)
        owner = selected(site, "catalog")
        if not owner_first:
            owner["state"] = "removed"
        before = owner_snapshot(site)
        add_consumers(site, optional)
        assert_calendar_installation(site, tab, owner, optional, owner_first)
        assert_connected_details(site, owner, optional)
        assert owner_snapshot(site) == before
        assert "org.calendar" not in site.client.get("/api/v1/organizations/other/plugins/org.catalog").text

    def test_uninstalled_consumer_explains_its_declared_use_without_granting_it(self):
        from tests.optional_fixture import selected
        from tests.test_reference_preview import _references

        site = _references(False)
        selected(site, "board")["state"] = "removed"
        details = site.client.get("/api/v1/organizations/atlas/plugins/org.board").json()
        assert details["reference_installation"] is None
        assert [(row["reason"], row["relation"]) for row in details["reference_uses"]] == [("inactive", "attachment")]

    def test_preview_withholds_confirmation_on_a_revoked_owner(self):
        from tests.optional_fixture import selected
        from tests.test_plugins_marketplace import _bound, _preview
        from tests.test_reference_preview import _references

        site = _references(True)
        owner = selected(site, "catalog")
        owner["state"] = "disabled"
        site.plugins._version_of(owner["plugin_version_id"])["protected"] = True
        plan = _preview(site, _bound(site), "org.catalog", "enable").json()
        assert plan["refusal"] == "reference_unavailable" and not plan["review"]
        assert owner["state"] == "disabled"

    def test_preview_tracks_revocation_without_authorizing_a_stale_confirmation(self):
        from tests.optional_fixture import selected
        from tests.test_plugins_marketplace import _bound, _preview
        from tests.test_reference_preview import _enable, _references

        site = _references(True)
        tab = _bound(site)
        board = selected(site, "board")
        board["state"] = "disabled"
        plan = _preview(site, tab, "org.board", "enable").json()
        assert plan["current_reference_uses"][0]["reason"] == "inactive"
        assert plan["reference_uses"][0]["reason"] == "connected"
        site.plugins._version_of(selected(site, "catalog")["plugin_version_id"])["protected"] = True
        assert _enable(site, tab, "board", plan["review"]).json()["error"] == "stale_review"
        assert board["state"] == "disabled"
        assert _preview(site, tab, "org.board", "enable").json()["reference_uses"][0]["reason"] == "approval"
        for user in site.storage.tables['"user"']:
            if user["organization_id"] == board["organization_id"]:
                user["is_admin"] = False
        assert site.client.get("/api/v1/organizations/atlas/plugins/org.board").status_code == 404

    async def test_queued_activation_rechecks_the_period_of_an_inactive_declared_consumer(self, switching_registry):
        wrapper, db, selected, _, _ = switching_registry
        owner = selected[0]
        change_inactive_consumer_period(db, selected)
        params = ReviewChangeParams(organization=owner["organization_id"], installation=owner["id"],
                                    version=owner["plugin_version_id"], mode="install")
        machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
        with pytest.raises(ValueError, match="stale installation review"):
            await machine.run(INSTALLER, ReviewPluginChangeAction(), params, {REGISTRY: wrapper})
        assert not any(q.startswith(("INSERT", "UPDATE", "DELETE")) for q in db.queries())
