"""Private wheels, selected releases and live registry answers for admission and replacement tests."""

import json
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
import yaml
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.events.projection import project

from tests.plugin_wheels import PASSPORT, wheel
from tests.recording_database import recording_pool
from tests.test_optional_connections import edge, item
from tests.test_plugins_check import CATALOG, MOMENT, World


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


def publication(tmp_path, evidence):
    """Simulate only the declared owner's visible local wheel and the selected evidence fault."""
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
    return world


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


def deployed_site(tmp_path, fault):
    """Return the previously deployed selection with exactly one broken invariant."""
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
    return site


def owner_snapshot(site):
    from maxitor_plugin_sdk.plugin_schema import reference_layout

    from tests.optional_fixture import selected

    installation = selected(site, "catalog")
    version = installation["plugin_version_id"]
    release = site.plugins._version_of(version)
    processes = tuple(
        (row["kind"], row["address"]) for row in site.plugins.tables["plugin_process"] if row["version_id"] == version
    )
    roles = ("owner",) if release["reference_targets"] else ()
    return (
        release["sha256"],
        (version, release["purl"], processes),
        (release["schema_name"], reference_layout(roles)),
        (installation["id"], release["database_user"], release["core_range"], release["reference_targets"]),
    )


def add_consumers(site, optional):
    """Projects is already selected. Calendar will become the owner's third consumer."""
    from tests.optional_fixture import selected

    store = site.plugins
    for name in ("projects", "calendar"):
        required = name == "calendar" and not optional
        version = store.offer("org." + name, name, name.title(), deployed=True, needs=("org.catalog",) if required else ())
        release = store._version_of(version)
        if not required:
            store.tables["plugin_optional_dependencies"].append(
                dict(plugin_version_id=version, passport_id="org.catalog", provider_name="catalog", version_range=">=1,<2")
            )
        release["reference_uses"] = json.dumps([
            dict(id=str(uuid4()), owner_passport_id="org.catalog", target_type="item", source_type=name,
                 relation="brief", contract_version=1)
        ])
        if name == "projects":
            store.tables["organization_plugin"].append(dict(
                selected(site, "board"), id=str(uuid4()), plugin_version_id=version, plugin_id=release["plugin_id"]
            ))


async def peer_approvals(selected, replacement):
    """Issue real approval evidence for the protected owner, varying only its binding and generation."""
    from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
    from maxitor.core.plugins.actions.controlled_handover_action import HandoverParams
    from maxitor.core.plugins.handover_controller import HandoverController
    from maxitor_plugin_sdk.events.sender import Sender
    from maxitor_plugin_sdk.events.writer_handover import WriterHandover

    from aoa.action_machine.domain import AssociationOne

    organization = selected[0]["organization_id"]
    owner, consumer = (row["plugin_version_id"] for row in selected)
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
    for mismatch in (
        {"organization_id": uuid4()}, {"ended_at": MOMENT}, {"wheel_digest": "d" * 64},
        {"organization_plugin": AssociationOne(id=scope.installation)},
        {"organization_plugin": AssociationOne(id=str(uuid4()))},
        {"plugin_version": AssociationOne(id=replacement)},
    ):
        evidence = grant.model_copy(update=mismatch)
        yield None, await control.peer_approval(scope)
    for evidence in (grant, grant.model_copy(update={"generation": uuid4()})):
        yield str(evidence.generation), await control.peer_approval(scope)


def selection_cases(optional):
    """The same direct connection must resolve identically in either registration order."""
    from maxitor_plugin_sdk.references import ReferenceDeclarations, ReferenceUse

    use = ReferenceUse(owner="test.owner", target="note", source="task", relation="attachment")
    consumer = item("consumer", edge("owner", optional), references=ReferenceDeclarations(version=1, uses=(use,)))
    owner = item("owner", references=ReferenceDeclarations(version=1, targets=("note",)))
    for peer, reason in (
        (None, "missing"),
        (replace(owner, organization="two"), "missing"),
        (replace(owner, approved=False), "approval"),
        (replace(owner, state="disabled"), "disabled"),
        (replace(owner, references=ReferenceDeclarations(version=1, targets=("other",))), "incompatible"),
        (owner, "connected"),
    ):
        for selected in ((consumer, peer), (peer, consumer)) if peer else ((consumer,),):
            yield selected, reason


def change_inactive_consumer_period(db, selected):
    """The queued install saw the same inactive consumer, but in an earlier registry period."""
    from datetime import timedelta

    owner, consumer = selected
    owner["state"] = "installing"
    consumer["state"] = "disabled"
    previous = db.answer

    def answer(sql, args):
        if "AS registry_period" in sql and args[1] is not None:
            earlier = MOMENT - timedelta(seconds=1)
            return [owner, dict(consumer, created_at=earlier, since=earlier)]
        return previous(sql, args)

    db.answer = answer
