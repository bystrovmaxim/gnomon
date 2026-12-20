"""Check one immutable release at review and resolve its direct uses against each organization separately."""

import json
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
import yaml
from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.events.projection import project

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.plugin_wheels import PASSPORT, wheel
from tests.recording_database import recording_pool
from tests.test_optional_connections import decide, edge, item
from tests.test_plugins_check import CATALOG, INSTALLER, MOMENT, VERSION, World


def reference_wheel(owner=CATALOG["id"], requirement=">=2.4,<3", *, package=None):
    passport = yaml.safe_load(PASSPORT)
    passport.update(
        passport=7, sdk=2, requires={"maxitor": ">=4.27,<5"}, dependencies=[CATALOG],
        references={
            "version": 1, "targets": ["note"],
            "uses": [{"owner": owner, "target": "item", "source": "note", "relation": "attachment"}],
        },
    )
    graph = {"schema_version": "2.1", "event_source": {"writer": passport["id"], "capture": False},
             "nodes": [], "edges": []}
    return wheel({
        "maxitor_notes/maxitor-plugin.yaml": yaml.safe_dump(passport),
        "maxitor_notes/event-contract.json": json.dumps(project(graph, passport["version"])),
        "maxitor_notes-0.4.0.dist-info/METADATA": (
            "Metadata-Version: 2.1\nName: maxitor-notes\nVersion: 0.4.0\n"
            f"Requires-Dist: maxitor-plugin-sdk{requirement}\n" + (f"Requires-Dist: {package}\n" if package else "")
        ),
    })


async def test_review_keeps_both_declarations_and_history_with_the_exact_release(tmp_path):
    world = World(tmp_path, data=reference_wheel())
    assert await world.run() == "active"
    statements = world.connection.statements
    queries = world.connection.queries()
    assert not any("p.passport_id = ANY(" in query for query in queries)
    for kind, fields in (
        ("target", {"target_type": "note"}),
        ("use", {"owner_passport_id": CATALOG["id"], "target_type": "item", "source_type": "note",
                 "relation": "attachment"}),
    ):
        rows = []
        for suffix in ("s", "_versions"):
            prefix = f"INSERT INTO plugin_reference_{kind}{suffix} ("
            (index,) = [i for i, q in enumerate(queries) if q.startswith(prefix)]
            assert queries.index("BEGIN") < index < queries.index("COMMIT")
            sql, values = statements[index]
            rows.append(dict(zip(sql.removeprefix(prefix).partition(")")[0].split(", "), values, strict=True)))
        current, history = rows
        expected = fields | {"plugin_version_id": VERSION, "contract_version": 1, "created_at": MOMENT}
        assert expected.items() <= current.items()
        assert current.items() <= history.items()
        assert history["valid_from_at"] == MOMENT and history["valid_to_at"] is None
    assert not any(q.startswith(("UPDATE plugin_reference_", "DELETE FROM plugin_reference_")) for q in queries)


@pytest.mark.parametrize("evidence", ["visible", "absent", "unrelated", "digest", "missing_wheel"])
async def test_optional_owner_distribution_checked_on_publication(tmp_path, evidence):
    """The direct dependency has no pip locator. Only a visible reviewed wheel proves the package name."""
    package = "httpx" if evidence == "unrelated" else "Stock.Tools>=2"
    world = World(tmp_path, data=reference_wheel(package=package))
    owner = yaml.safe_load(PASSPORT)
    owner.update(id=CATALOG["id"], name=CATALOG["name"], version="2.1.0")
    digest = world.store.put(wheel({
        "maxitor_notes/maxitor-plugin.yaml": yaml.safe_dump(owner),
        "maxitor_notes-0.4.0.dist-info/METADATA": None,
        "stock_tools-2.1.0.dist-info/METADATA": (
            "Metadata-Version: 2.1\nName: stock-tools\nVersion: 2.1.0\nRequires-Dist: maxitor-plugin-sdk>=1,<2\n"
        ),
    }))
    path = tmp_path / "wheels" / f"{digest}.whl"
    if evidence == "digest":
        path.chmod(0o600)
        path.write_bytes(wheel())
    if evidence == "missing_wheel":
        path.unlink()

    def answer(query, args):
        if "p.passport_id = ANY(" in query:
            assert args == ("0b9c2c8e-9a43-4d0e-8f3f-5d0f1b8b6a11", [CATALOG["id"]])
            assert "(p.owner_organization_id IS NULL OR p.owner_organization_id = $1::text::uuid)" in query
            assert "p.state = 'listed'" in query and "v.state = 'active'" in query
            if evidence == "absent":
                return []
            return [dict(id=str(uuid4()), plugin_id=str(uuid4()), passport_id=owner["id"], version="2.1.0", sha256=digest)]
        return world.answer(query, args)

    world.connection.answer = answer
    outcome = await world.run()
    expected = "active" if evidence in ("absent", "unrelated") else "rejected"
    assert outcome == expected
    statements = world.connection.statements
    (lookup,) = [i for i, (query, _) in enumerate(statements) if "p.passport_id = ANY(" in query]
    assert any(args == ("plugins:event-inventory",) for _, args in statements[:lookup])
    assert statements[-1] == ("SELECT pg_advisory_unlock(hashtext($1))", (f"check:{VERSION}",))
    if expected == "rejected":
        assert statements[lookup + 1][0] == "ROLLBACK"
        assert not world.updates("plugin")
        assert not any(query.startswith("INSERT INTO plugin_reference_") for query, _ in statements)
        if evidence == "visible":
            assert "must be installed separately" in world.updates("plugin_version")[-1][1][1]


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
        PluginVersionCoreEntity,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import REGISTRY_ENTITIES
    from schema.build import compile_schema
    from schema.plugins.plugin_reference_target_versions import plugin_reference_target_versions
    from schema.plugins.plugin_reference_targets import plugin_reference_targets
    from schema.plugins.plugin_reference_use_versions import plugin_reference_use_versions
    from schema.plugins.plugin_reference_uses import plugin_reference_uses
    from sqlalchemy import UniqueConstraint

    from tests.schema_parity import assert_history, assert_parity

    sql = compile_schema()["plugin_references"]
    assert sql == (MIGRATIONS / "plugins/0015_plugin_references.sql").read_text()
    for model, table, history, fields in [
        (PluginReferenceTargetCoreEntity, plugin_reference_targets, plugin_reference_target_versions,
         ["plugin_version_id", "target_type"]),
        (PluginReferenceUseCoreEntity, plugin_reference_uses, plugin_reference_use_versions,
         ["plugin_version_id", "owner_passport_id", "target_type", "source_type", "relation"]),
    ]:
        assert model in REGISTRY_ENTITIES
        assert_parity(model, table, references={"plugin_version": "plugin_version_id"})
        assert_history(table, history)
        name = table.name.removeprefix("plugin_")
        assert name in PluginVersionCoreEntity.model_fields
        assert PluginRegistryStorage.versioned[table.name] == (history.name, ("id",))
        assert [key.target_fullname for key in table.foreign_keys] == ["plugins.plugin_version.id"]
        assert any(isinstance(c, UniqueConstraint) and list(c.columns.keys()) == fields for c in table.constraints)
        assert any(index.unique and index.dialect_options["postgresql"]["where"] is not None for index in history.indexes)
        pair = f"{table.name}, {history.name}"
        assert f"GRANT SELECT, INSERT ON {pair} TO maxitor_installer;" in sql
        assert f"REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON {pair} FROM CURRENT_USER;" in sql
    assert any(next(iter(index.columns.keys())) == "owner_passport_id" for index in plugin_reference_uses.indexes)
    assert sql.count("EXCLUDE USING gist") == 2
    assert "maxitor_plugin" not in sql and sql.count("GRANT ") == 2


@pytest.mark.parametrize("optional", [True, False])
async def test_only_current_local_connections_to_matching_types_admit_a_use(optional):
    from maxitor.core.plugins.actions.resolve_reference_uses_action import (
        ResolveReferenceUsesAction,
        ResolveReferenceUsesParams,
    )
    from maxitor_plugin_sdk.references import ReferenceDeclarations, ReferenceUse

    use = ReferenceUse(owner="test.owner", target="note", source="task", relation="attachment")
    consumer = item("consumer", edge("owner", optional), references=ReferenceDeclarations(version=1, uses=(use,)))
    owner = item("owner", references=ReferenceDeclarations(version=1, targets=("note",)))
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    for peer, reason in (
        (None, "missing"),
        (replace(owner, organization="two"), "missing"),
        (replace(owner, approved=False), "approval"),
        (replace(owner, state="disabled"), "disabled"),
        (replace(owner, references=ReferenceDeclarations(version=1, targets=("other",))), "incompatible"),
        (owner, "connected"),
    ):
        for selected in ((consumer, peer), (peer, consumer)) if peer else ((consumer,),):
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


@pytest.fixture
async def switching_registry():
    organization, owner, consumer, replacement = (str(uuid4()) for _ in range(4))
    selected = [
        dict(id=str(uuid4()), organization_id=organization, plugin_id=str(uuid4()), plugin_version_id=version,
             state="enabled", since=MOMENT, created_at=MOMENT, updated_at=None)
        for version in (owner, consumer)
    ]
    releases = {
        version: dict(
            id=version, plugin_id=selection["plugin_id"], name=name, passport_id=f"test.{name}", title=name,
            state="active", version="1.0.0", core_range=">=4,<5", sha256="a" * 64, protected=None,
            reference_targets=None, reference_uses=None,
        )
        for version, selection, name in zip((owner, consumer), selected, ("owner", "consumer"), strict=True)
    }
    releases[replacement] = releases[owner] | {"id": replacement, "version": "1.1.0", "sha256": "b" * 64}
    releases[owner]["reference_targets"] = json.dumps([dict(id=str(uuid4()), target_type="note", contract_version=1)])
    releases[consumer]["reference_uses"] = json.dumps([
        dict(id=str(uuid4()), target_type="note", owner_passport_id="test.owner", source_type="task",
             relation="attachment", contract_version=1)
    ])

    def answer(sql, args):
        if "AS registry_period" in sql:
            assert args[0] == organization
            return selected
        if "AS protected" in sql:
            return [releases[key] for key in args[0]]
        if "FROM plugin_dependency " in sql:
            return [dict(id=str(uuid4()), version_id=consumer, passport_id="test.owner", version_range=">=1,<2")]
        return []

    pool, db = recording_pool(answer)
    store = PluginRegistryStorage(pool=pool)
    await store.open()
    try:
        wrapper = PluginRegistryStorageWrapper(PluginRegistryStorageWrapper(store))
        yield wrapper, db, selected, releases, replacement
    finally:
        await store.close()


async def test_owner_replacement_checks_existing_required_consumers_before_switch(switching_registry):
    wrapper, db, selected, _, replacement = switching_registry
    organization = selected[0]["organization_id"]
    owner, consumer = (row["plugin_version_id"] for row in selected)
    versions = await wrapper.releases([owner, consumer, replacement])
    assert len([sql for sql in db.queries() if "plugin_reference_" in sql]) == 1
    target, use, legacy = versions
    assert target.reference_targets.entities[0].plugin_version.id == owner
    assert use.reference_uses.entities[0].plugin_version.id == consumer
    assert legacy.reference_targets.is_loaded and not legacy.reference_targets.ids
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
    from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
    from maxitor.core.plugins.actions.controlled_handover_action import HandoverParams
    from maxitor.core.plugins.handover_controller import HandoverController
    from maxitor_plugin_sdk.events.sender import Sender
    from maxitor_plugin_sdk.events.writer_handover import WriterHandover

    from aoa.action_machine.domain import AssociationOne

    wrapper, db, selected, releases, replacement = switching_registry
    organization = selected[0]["organization_id"]
    owner, consumer = (row["plugin_version_id"] for row in selected)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    params = ReviewChangeParams(organization=organization, installation=selected[1]["id"], version=consumer, mode="switch")
    releases[owner]["protected"] = str(uuid4())
    scope = HandoverParams(organization=organization, installation=selected[1]["id"],
                           source=uuid4(), target=consumer, digest="a" * 64)
    grant = OrganizationJournalGrantCoreEntity.partial(
        organization_id=UUID(organization), organization_plugin=AssociationOne(id=selected[0]["id"]),
        plugin_version=AssociationOne(id=owner), wheel_digest="a" * 64, generation=uuid4(), ended_at=None,
    )

    async def current(org):
        assert org == organization
        return evidence

    sender = Sender("consumer/1", None)
    control = HandoverController(scope, sender.owner, WriterHandover(sender), 1, current_approval=current)
    with pytest.raises(ValueError, match="dependency"):
        await machine.run(INSTALLER, ReviewPluginChangeAction(), params, {REGISTRY: wrapper})
    for mismatch in (
        {"organization_id": uuid4()}, {"ended_at": MOMENT}, {"wheel_digest": "d" * 64},
        {"organization_plugin": AssociationOne(id=scope.installation)},
        {"organization_plugin": AssociationOne(id=str(uuid4()))},
        {"plugin_version": AssociationOne(id=replacement)},
    ):
        evidence = grant.model_copy(update=mismatch)
        proposal = params.model_copy(update={"peer_approval": await control.peer_approval(scope)})
        with pytest.raises(ValueError, match="dependency"):
            await machine.run(INSTALLER, ReviewPluginChangeAction(), proposal, {REGISTRY: wrapper})
    previous = None
    for evidence in (grant, grant.model_copy(update={"generation": uuid4()})):
        proposal = params.model_copy(update={"peer_approval": await control.peer_approval(scope)})
        decision = await machine.run(INSTALLER, ReviewPluginChangeAction(), proposal, {REGISTRY: wrapper})
        assert [use.reason for use in decision.reference_uses] == ["connected"]
        assert next(s for s in decision.selections if s.version_id == owner).generation == str(evidence.generation)
        assert decision.effects != previous
        previous = decision.effects
    assert not any(q.startswith(("INSERT", "UPDATE", "DELETE")) for q in db.queries())


@pytest.mark.parametrize("fault", ["digest", "target", "relation", "lost", "layout", None])
async def test_activation_rechecks_an_already_deployed_reference_release(tmp_path, fault):
    from tests.test_plugins_deploy import VERSION as INSTALLED
    from tests.test_plugins_deploy import World as Deployment

    site = Deployment(tmp_path, deployed="notes_0_4_0")
    site.sha = site.store.put(reference_wheel())
    if fault == "digest":
        path = tmp_path / "wheels" / f"{site.sha}.whl"
        path.chmod(0o600)
        path.write_bytes(b"unreviewed wheel")

    def answer(sql, args):
        if "c.relname=ANY" in sql and fault != "layout":
            from maxitor_plugin_sdk.plugin_schema import reference_layout

            return [dict(relname=name, columns=columns) for name, columns in reference_layout(("owner", "consumer")).items()]
        if "AS protected" in sql:
            [release] = site.releases()
            if fault != "lost":
                release["reference_targets"] = json.dumps([
                    dict(id=str(uuid4()), target_type="other" if fault == "target" else "note", contract_version=1)
                ])
                release["reference_uses"] = json.dumps([
                    dict(id=str(uuid4()), owner_passport_id=CATALOG["id"], target_type="item", source_type="note",
                         relation="citation" if fault == "relation" else "attachment", contract_version=1)
                ])
            return [release]
        if "FROM plugin_optional_dependencies" in sql:
            return [dict(id=str(uuid4()), version_id=INSTALLED, passport_id=CATALOG["id"],
                         provider_name=CATALOG["name"], version_range=CATALOG["version"])]
        return site.answer(sql, args)

    site.connection.answer = answer
    assert await site.run() == ("failed" if fault else "enabled")
    if fault:
        assert not any("enabled" in values for sql, values in site.connection.statements
                       if sql.startswith("UPDATE organization_plugin SET"))
