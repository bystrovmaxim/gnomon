"""The installer and the offline author check review the same version evidence."""

import json
from hashlib import sha256
from importlib.metadata import version
from uuid import uuid4

import pytest
import yaml
from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel

from tests.plugin_wheels import PASSPORT
from tests.test_event_wheels import PATH, RELEASE, artifact
from tests.test_plugins_check import World

FILE = "maxitor_notes/maxitor-plugin.yaml"
WRITER = RELEASE["producer"]
KEY = WRITER + ":ItemAddedEvent"


def writer(*, wire="string", release="0.4.0", **changes):
    passport = yaml.safe_load(PASSPORT)
    passport.update(
        passport=5,
        sdk=2,
        dependencies=[{"extension": "events", "version": ">=1,<2"}],
        events={"sends": [{"event": "ItemAddedEvent", "channels": ["business"], "levels": ["info"]}]},
    )
    passport.update(changes)
    payload = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"title": {"type": wire}},
        "required": ["title"],
    }
    item = {
        "qualified_name": KEY,
        "organization": "address",
        "payload": payload,
        "pairs": [{"channel": "business", "level": "info"}],
    }
    evidence = {**RELEASE, "catalog": {KEY: item}, "events": {KEY: item}, "capture": True}
    from tests.test_event_wheels import META

    return artifact(**{
        FILE: yaml.safe_dump({**passport, "version": release}),
        PATH: json.dumps({**evidence, "version": release}),
        META: None,
        META.replace("0.4.0", release): f"Name: maxitor-notes\nVersion: {release}\nRequires-Dist: maxitor-plugin-sdk>=2,<3\n",
    })


async def test_review_registers_history_and_version_in_one_transaction(tmp_path):
    world = World(tmp_path, data=writer())
    assert await world.run() == "active"
    sql = world.connection.queries()
    for name in ("type", "offer", "capture"):
        for suffix in ("s", "_versions"):
            i = next(i for i, q in enumerate(sql) if q.startswith(f"INSERT INTO plugin_event_{name}{suffix} "))
            assert sql.index("BEGIN") < i < sql.index("COMMIT")
    assert not any("INSERT INTO organization_journal_grants" in q for q in sql)


async def test_failed_contract_history_rolls_back_review(tmp_path, monkeypatch):
    world = World(tmp_path, data=writer())
    execute = world.connection.execute

    async def fail(sql, *args):
        if sql.startswith("INSERT INTO plugin_event_offer_versions "):
            raise RuntimeError("unavailable")
        return await execute(sql, *args)

    monkeypatch.setattr(world.connection, "execute", fail)
    assert await world.run() == "rejected"
    assert "ROLLBACK" in world.connection.queries()
    assert not any("active" in values for _, values in world.updates("plugin_version"))


@pytest.mark.parametrize(
    "changes",
    [
        {"dependencies": []},
        {"dependencies": [{"extension": "events", "version": ">=2,<1"}]},
        {"events": {"journal": {"scope": "organization", "receiver": "/events/organization"}}},
        {"events": {"sends": [{"event": "FakeEvent", "channels": ["security"], "levels": ["critical"]}]}},
    ],
)
async def test_private_upload_and_marketplace_refuse_inconsistent_claims(tmp_path, changes):
    data = writer(**changes)
    with pytest.raises(WheelRefusedError):
        read_wheel(data)
    world = World(tmp_path, data=data)
    assert await world.run() == "rejected"
    assert not any("INSERT INTO plugin_event_" in q for q in world.connection.queries())


def test_offline_inventory_checks_wheel_before_accepting_or_replacing_it(tmp_path):
    from maxitor_plugin_sdk.events.inventory import read_catalogs

    data = writer()
    (tmp_path / "notes.whl").write_bytes(data)
    entry = {"id": WRITER, "version": "0.4.0", "wheel": "notes.whl", "sha256": sha256(data).hexdigest()}
    path = tmp_path / "inventory.json"
    path.write_text(json.dumps({"releases": [entry]}))
    assert read_catalogs([path]).writers[0].producer == WRITER
    (tmp_path / "notes.whl").write_bytes(data + b"changed")
    with pytest.raises(ValueError, match="digest"):
        read_catalogs([path])


def test_cli_checks_active_and_selected_versions(tmp_path, capsys):
    import io
    from zipfile import ZipFile

    from maxitor.web.plugin_check import main

    folder = tmp_path / "src" / "maxitor_notes"
    folder.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="maxitor-notes"\nversion="0.4.0"\ndependencies=["maxitor-plugin-sdk>=2,<3"]\n'
    )
    with ZipFile(io.BytesIO(writer())) as archive:
        for file in archive.namelist():
            if file.startswith("maxitor_notes/") and file.endswith((".yaml", ".json")):
                (folder / file.split("/")[-1]).write_bytes(archive.read(file))
    args = [str(tmp_path), "--core", version("maxitor")]
    assert main(args) == 1
    assert "extension_missing" in capsys.readouterr().out
    for state in ("active", "selected"):
        path = tmp_path / f"{state}.json"
        path.write_text(json.dumps({state: {"events": "1.0.0" if state == "active" else "2.0.0"}}))
        args.extend(["--event-catalog", str(path)])
    assert main(args) == 1
    assert "extension_range" in capsys.readouterr().out
    path.write_text(json.dumps({"selected": {"events": "1.0.0"}}))
    assert main(args) == 0


def _registry(data, key="version"):
    contents = read_wheel(data)
    doc, evidence = contents.passport, contents.contract
    catalog = []
    for item in evidence["catalog"].values():
        raw = json.dumps(item["payload"])
        catalog.append(dict(
            id=str(uuid4()), name=item["qualified_name"].split(":")[1], payload=raw,
            digest=sha256(raw.encode()).hexdigest(), pairs=[dict(p, id=str(uuid4())) for p in item["pairs"]],
        ))
    rules = [
        {**rule, "id": str(uuid4()), "ordinal": ordinal, "schema": json.dumps(evidence["receivers"][rule["receiver"]]),
         "name_ids": [str(uuid4()) for _ in rule["events"]]}
        for ordinal, rule in enumerate(doc["events"].get("receives", []))
    ]
    dependencies = [
        dict(key=str(uuid4()), **edge) for edge in doc["dependencies"] if "id" in edge
    ]
    return dict(
        version_id=key, plugin_id=str(uuid4()), passport_id=doc["id"], name=doc["name"], version=doc["version"],
        sha256=sha256(data).hexdigest(), core_range=doc["requires"]["maxitor"],
        declarations=json.dumps(dict(
            catalog=catalog, capture=str(uuid4()) if evidence["capture"] else None, rules=rules,
            dependencies=[d for d in dependencies if not d.get("optional")],
            optional=[d for d in dependencies if d.get("optional")], journal=None,
        )),
    )


def _observer(source=WRITER, event="ItemAddedEvent", *, optional=False, provider="notes", invalid=False):
    from maxitor_plugin_sdk.events.received_event import ReceivedEvent
    from pydantic import BaseModel, ConfigDict

    class Added(BaseModel):
        model_config = ConfigDict(frozen=True, extra="forbid")
        title: str

    path = "/events/created"
    doc = yaml.safe_load(PASSPORT)
    doc.pop("database")
    doc.update(
        id="org.test.observer",
        name="observer",
        passport=5,
        sdk=2,
        dependencies=[
            {"extension": "events", "version": ">=1,<2"},
            {"id": WRITER, "version": ">=0.4,<2", "source": {"pip": "maxitor-notes"}},
        ],
    )
    if optional:
        doc["passport"] = 6
        doc["dependencies"][1] = {"optional": True, "id": WRITER, "name": provider, "version": ">=0.4,<2"}
    selector = {"writer": source, "event": event, "channels": ["business"], "levels": ["info"]}
    doc["events"] = {
        "receives": [
            {"from": source, "events": [event], "channels": ["business"], "levels": ["info"], "receiver": path}
        ]
    }
    binding = {
        "action": "observer.ItemAction",
        "path": path,
        "route": "/p/observer/api/{organization}" + path,
        "roles": ["maxitor_plugin_sdk.events.events_role.EventsRole"],
        "subscriptions": [selector],
        "envelope": ReceivedEvent[Added].model_json_schema(),
    }
    if invalid:
        binding["route"] = "/wrong"
    evidence = {**RELEASE, "producer": doc["id"], "receivers": {path: binding}}
    from tests.test_event_wheels import META

    # This independent fixture distribution has no Python package dependency on the writer.
    return artifact(
        **{
            FILE: yaml.safe_dump(doc),
            PATH: json.dumps(evidence),
            META: None,
            "observer-0.4.0.dist-info/METADATA": "Name: observer\nVersion: 0.4.0\nRequires-Dist: maxitor-plugin-sdk>=2,<3\n",
        }
    )


@pytest.mark.parametrize(
    ("source", "event", "valid"),
    [
        (WRITER, "ItemAddedEvent", True),
        ("org.test.indirect", "ItemAddedEvent", False),
        (WRITER, "OtherEvent", False),
        ("core", "InvitationAcceptedEvent", False),
    ],
)
async def test_offline_and_installer_agree_on_direct_writer(tmp_path, capsys, source, event, valid):
    import io
    from zipfile import ZipFile

    from maxitor.web.plugin_check import main

    data, plugin = writer(), _observer(source, event)
    (tmp_path / "notes.whl").write_bytes(data)
    path = tmp_path / "catalog.json"
    path.write_text(
        json.dumps(
            {
                "active": {"events": "1.0.0"},
                "releases": [
                    {"id": WRITER, "version": "0.4.0", "wheel": "notes.whl", "sha256": sha256(data).hexdigest()}
                ],
            }
        )
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="observer"\nversion="0.4.0"\ndependencies=["maxitor-plugin-sdk>=2,<3"]\n'
    )
    with ZipFile(io.BytesIO(plugin)) as archive:
        for name in (FILE, PATH, "maxitor_notes/navigation.yaml"):
            file = tmp_path / "src" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(archive.read(name))
    code = main([str(tmp_path), "--core", version("maxitor"), "--event-catalog", str(path)])
    output = capsys.readouterr().out
    assert code == (0 if valid else 1), output
    if not valid:
        assert source in output and "event_contract" in output
    world = World(tmp_path, data=plugin)
    world.connection.answer = lambda sql, args: (
        [_registry(data)] if "AS declarations" in sql else world.answer(sql, args)
    )
    assert await world.run() == ("active" if valid else "rejected")
    if not valid:
        assert not any("INSERT INTO plugin_event_" in q for q in world.connection.queries())


async def _review(rows, **changes):
    from maxitor.core.plugins.actions.check_event_inventory_action import (
        CheckEventInventoryAction,
        EventInventoryParams,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.recording_database import recording_pool
    from tests.test_plugins_check import INSTALLER

    pool, _ = recording_pool(lambda sql, _: rows if "AS declarations" in sql else None)
    store = PluginRegistryStorage(pool=pool)
    await store.open()
    try:
        machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
        return await machine.run(
            INSTALLER, CheckEventInventoryAction(), EventInventoryParams(**changes),
            {REGISTRY: PluginRegistryStorageWrapper(store)},
        )
    finally:
        await store.close()


async def test_new_major_in_range_cannot_orphan_existing_subscriber():
    from maxitor.core.errors import ConflictError

    rows = [_registry(writer(), "notes"), _registry(_observer(), "observer")]
    await _review(rows, version_id="observer")
    candidate = {**yaml.safe_load(PASSPORT), "version": "1.0.0"}
    with pytest.raises(ConflictError) as refused:
        await _review(rows, candidate=json.dumps(candidate), digest="b" * 64)
    assert "1.0.0" in refused.value.details["detail"] and "ItemAddedEvent" in refused.value.details["detail"]
    with pytest.raises(ConflictError) as refused:
        await _review(rows, candidate=json.dumps({**candidate, "version": "0.4.0"}), digest="b" * 64)
    assert "digest" in refused.value.details["detail"]


@pytest.mark.parametrize(
    ("active", "selected", "reason"),
    [(None, "1.0.0", "extension_missing"), ("1.0.0", "2.0.0", "extension_range"), ("1.0.0", "1.0.0", None)],
)
async def test_final_admission_rechecks_declarations_and_both_states(active, selected, reason):
    from types import SimpleNamespace

    from maxitor.core.errors import ConflictError
    from maxitor.core.plugins.actions.admit_requirements import admit
    from maxitor_plugin_sdk.extensions.release import Release

    rows = [_registry(writer(), "notes"), _registry(_observer(), "observer")]

    class Store:
        async def extension_requirements(self, ids):
            return [
                SimpleNamespace(
                    plugin_version=SimpleNamespace(id=ids[0]), extension_key="events", version_range=">=1,<2"
                )
            ]

        async def active_extensions(self):
            return [SimpleNamespace(extension_key="events", version=active)] if active else []

        def selected_extensions(self):
            return [Release("events", selected)]

    if reason:
        with pytest.raises(ConflictError) as failed:
            await admit(Store(), rows[1])
        assert failed.value.reason == reason
        return
    assert await admit(Store(), rows[1])
    await _review(rows, version_id="observer", digest=rows[1]["sha256"])
    with pytest.raises(ConflictError, match="event_contract"):
        await _review(rows, version_id="observer", digest="a" * 64)
    rows.pop(0)
    with pytest.raises(ConflictError, match="event_contract"):
        await _review(rows, version_id="observer")


async def test_upgrade_and_startup_recheck_installed_subscribers():
    from maxitor.core.extensions.compatibility import installed_conflicts
    from maxitor.core.schemas import CoreSchemas
    from maxitor_plugin_sdk.core_target import select_core
    from maxitor_plugin_sdk.extensions.lock import Entry

    class Session:
        async def fetch(self, sql):
            if "AS declarations" in sql:
                return [_registry(_observer("core", "InvitationAcceptedEvent"))]
            return [
                dict(
                    organization_id="org", version_id="version",
                    passport_id="org.test.observer",
                    version="0.4.0",
                    extension_key="events",
                    version_range=">=1,<2",
                )
            ]

    entry = Entry("events", "maxitor-extension-events", "1.0.0", "events.whl", "a" * 64, {})
    for target in (None, select_core(version("maxitor"))):
        issues = await installed_conflicts(Session(), CoreSchemas(), (entry,), target)
        assert len(issues) == 1 and "incompatible envelope" in issues[0] and "core" in issues[0]


def test_journal_authority_is_separate_and_bound_to_the_exact_installation():
    from maxitor_plugin_sdk.events.journal_policy import approved

    request = dict(organization="org", installation="instance", version="one", digest="f" * 64)
    grant = dict(
        organization_id="org",
        organization_plugin_id="instance",
        plugin_version_id="one",
        wheel_digest="f" * 64,
        ended_at=None,
    )
    assert not approved(None, **request)
    assert approved(grant, **request)
    for field in request:
        assert not approved(grant, **{**request, field: "other"})
    assert not approved({**grant, "ended_at": "closed"}, **request)


@pytest.mark.parametrize(("case", "expected"), [
    ("empty", ["pending"]),
    ("single", ["compatible"]),
    ("two", ["compatible", "compatible"]),
    ("identity", ["incompatible"]),
    ("field", ["incompatible"]),
    ("local", []),
])
async def test_optional_inventory_matches_author_and_nested_marketplace(tmp_path, capsys, case, expected):
    import io
    from zipfile import ZipFile

    from maxitor.web.plugin_check import main

    releases = []
    rows = []
    for number in {"empty": (), "local": (), "two": ("0.4.0", "0.5.0")}.get(case, ("0.4.0",)):
        raw = writer(wire="integer" if case == "field" else "string", release=number)
        wheel = tmp_path / f"catalog-{number}.whl"
        wheel.write_bytes(raw)
        rows.append(_registry(raw, number))
        releases.append(dict(id=WRITER, version=number, wheel=wheel.name, sha256=rows[-1]["sha256"]))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"active": {"events": "1.4.0"}, "releases": releases}))
    data = _observer(optional=True, provider="other" if case == "identity" else "notes", invalid=case == "local")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="observer"\nversion="0.4.0"\ndependencies=["maxitor-plugin-sdk>=2,<3"]\n'
    )
    with ZipFile(io.BytesIO(data)) as archive:
        for name in (FILE, PATH, "maxitor_notes/navigation.yaml"):
            file = tmp_path / "src" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(archive.read(name))
    code = main([str(tmp_path), "--core", version("maxitor"), "--event-catalog", str(catalog)])
    output = capsys.readouterr().out
    world = World(tmp_path, data=data)
    world.connection.answer = lambda sql, args: rows if "AS declarations" in sql else world.answer(sql, args)
    decision = await world.run()
    if case == "local":
        assert code == 1 and decision == "rejected"
        assert "wrong receiver route" in output and "wrong receiver route" in str(world.updates("plugin_version"))
        return
    assert code == 0 and decision == "active", (output, world.updates("plugin_version"))
    assert any(q.startswith("INSERT INTO plugin_event_subscriptions ") for q in world.connection.queries())
    assert not any(q.startswith("INSERT INTO organization_plugin ") for q in world.connection.queries())
    result = await _review([*rows, _registry(data, "observer")], version_id="observer")
    assert [item.status for item in result.diagnostics] == expected
    for item in result.diagnostics:
        assert item.writer == WRITER and item.ordinal == 0 and item.receiver == "/events/created"
        assert item.message in output
    if case == "field":
        assert "fields.title" in output
    if case == "identity":
        assert "other" in output and "notes" in output


async def test_late_provider_can_be_listed_without_enabling_an_incompatible_optional_rule():
    from maxitor.core.errors import ConflictError

    observer = _registry(_observer(optional=True), "observer")
    data = writer(wire="integer")
    contents = read_wheel(data)
    result = await _review(
        [observer], candidate=json.dumps(contents.passport), contract=json.dumps(contents.contract),
        digest=sha256(data).hexdigest(), distribution=contents.dist_name,
    )
    mismatch, = result.diagnostics
    assert mismatch.status == "incompatible" and "fields.title" in mismatch.reason
    assert mismatch.digest == sha256(data).hexdigest() and not mismatch.matches
    source = _registry(data, "source")
    saved = json.loads(source["declarations"])
    saved["catalog"][0]["digest"] = "0" * 64
    source["declarations"] = json.dumps(saved)
    with pytest.raises(ConflictError) as failed:
        await _review([observer, source], version_id="observer")
    assert "payload schema digest mismatch" in failed.value.details["detail"]
