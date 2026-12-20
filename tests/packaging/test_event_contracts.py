"""Exercise the service exporters, the actual release archives and a plain graph-builder install."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tarfile
import tomllib
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
import yaml
from maxitor.graph_builder.config import read_config
from maxitor.graph_builder.schemas import check_graph
from maxitor.graph_builder.writer import build

ROOT = Path(__file__).resolve().parents[2]
NOTES = "io.github.bystrovmaxim.notes"
DIAGRAMS = {f"maxitor-plugin-diagram-{letter}": f"maxitor_diagram_{letter}" for letter in ("a", "b")}
SERVICE_EXAMPLES = {
    "maxitor": "ReportExtensionRefusalAction",
    "maxitor-plugin-template": "RenameItemAction",
    "maxitor-plugin-event-log": "OrganizationEventAction",
    "maxitor-plugin-dashboard": "ReadItemAction",
    "plugin-installer": "TakeUpPendingAction",
    "plugin-runner": "TakeUpRunningAction",
}


@pytest.fixture(scope="module")
def exports() -> dict[str, dict[str, Any]]:
    graphs = {g.name: g for g in read_config(ROOT / "graph-builder.toml")}
    result = {}
    for name in (*SERVICE_EXAMPLES, *DIAGRAMS):
        first = build(graphs[name])
        assert first == build(graphs[name]), name
        assert first["schema_version"] == "2.1", name
        result[name] = first
    return result


def test_actions_are_local_including_internal_actions(exports: dict[str, dict[str, Any]]) -> None:
    actions = {name: {node["label"] for node in doc["nodes"] if node["type"] == "Action"} for name, doc in exports.items()}
    for name, own in SERVICE_EXAMPLES.items():
        assert [key for key, values in actions.items() if own in values] == [name]
    assert [key for key, values in actions.items() if "DeployAndInstallAction" in values] == ["plugin-installer"]
    for name in DIAGRAMS:
        assert {"ReadDiagramAction", "ReadDetailAction", "ListDiagramMilestonesAction",
                "FollowContractAction", "ReadFollowAnchorAction"} == actions[name]
    for name, doc in exports.items():
        assert not any(node["id"].startswith(("maxitor_probe.", "maxitor_events.", "maxitor.repo_graph_port.")) for node in doc["nodes"])
        if name == "maxitor":
            assert any(node["id"].startswith("maxitor.web.") for node in doc["nodes"])


def _declared_actions() -> Iterator[tuple[str, str, ast.ClassDef]]:
    """Find actions independently of the service exporters, including internal modules."""
    packages = ROOT / "packages"
    folders = {
        "maxitor": ("maxitor/maxitor-web/maxitor/web", "maxitor/maxitor-core/maxitor/core"),
        "maxitor-plugin-template": ("maxitor-plugin-template/src/maxitor_notes",),
        "maxitor-plugin-event-log": ("maxitor-plugin-event-log/src/maxitor_event_log",),
        "maxitor-plugin-dashboard": ("maxitor-plugin-dashboard/src/maxitor_dashboard",),
        **{name: (f"{name}/src/{module}",) for name, module in DIAGRAMS.items()},
        "plugin-installer": ("maxitor/tools/plugin-installer/maxitor/plugin_installer",),
        "plugin-runner": ("maxitor/tools/plugin-runner/maxitor/plugin_runner",),
    }
    for service, roots in folders.items():
        for folder in roots:
            root = packages / folder
            package = root.parent if service.startswith("maxitor-plugin-") else root.parent.parent
            for file in root.rglob("*.py"):
                if "_web" in file.parts:
                    continue
                for item in ast.parse(file.read_text(encoding="utf-8")).body:
                    if not isinstance(item, ast.ClassDef) or not item.name.endswith("Action") or not item.bases:
                        continue
                    name = ".".join((*file.relative_to(package).with_suffix("").parts, item.name))
                    yield service, name, item


def _action_services(service: str, name: str, item: ast.ClassDef) -> set[str]:
    """Only the shared plugin package assigns actions to processes by their accepted roles."""
    processes = {"InstallerRole": "plugin-installer", "RunnerRole": "plugin-runner"}
    owners = {service}
    if name.startswith("maxitor.core.plugins."):
        roles = {
            ast.unparse(role)
            for check in item.decorator_list
            if isinstance(check, ast.Call) and ast.unparse(check.func) == "check_roles"
            for role in check.args
        }
        owners = {processes.get(role, service) for role in roles} or {service}
    return owners


def test_every_action_belongs_to_exactly_the_services_that_use_it(exports: dict[str, dict[str, Any]]) -> None:
    """A shared plugin action must have both a role and a caller in every service that loads it."""
    actual = {name: {n["id"] for n in doc["nodes"] if n["type"] == "Action"} for name, doc in exports.items()}
    called = {
        owner: {
            edge["target_id"]
            for edge in doc["edges"]
            if edge["type"] == "@depends"
            and edge["source_id"] != edge["target_id"]
            and edge["source_id"] in actual[owner]
        }
        for owner, doc in exports.items()
    }
    for service, name, item in _declared_actions():
        owners = _action_services(service, name, item)
        assert {key for key, ids in actual.items() if name in ids} == owners, name
        if len(owners) > 1:
            missing = {owner for owner in owners if name not in called[owner]}
            assert not missing, (name, missing)


def test_discovery_includes_a_new_internal_module(tmp_path: Path) -> None:
    template = ROOT / "packages/maxitor-plugin-template/src/maxitor_notes/actions/follow_contract_action.py"
    (tmp_path / "internal.py").write_text(template.read_text().replace("FollowContract", "InternalCount"))
    doc = _fixture(f"""
import maxitor_notes
from maxitor_notes.build_graph import main
maxitor_notes.__path__.append({str(tmp_path)!r})
main()
""")
    assert "maxitor_notes.internal.InternalCountAction" in {node["id"] for node in doc["nodes"]}


def test_writers_keep_local_links_and_unoffered_types(exports: dict[str, dict[str, Any]]) -> None:
    from maxitor_plugin_sdk.events.projection import project

    notes = exports["maxitor-plugin-template"]
    assert {"field", "domain_event", "@emits"} <= {edge["type"] for edge in notes["edges"]}
    release = project(notes, "0.1.0")
    assert release["producer"] == NOTES
    assert release["capture"]
    assert set(release["events"]) == {f"{NOTES}:ItemAddedEvent", f"{NOTES}:ItemRenamedEvent"}
    for name in (
        "NoteAddedEvent", "NoteEditedEvent", "NoteDeletedEvent", "NoteChangeRevertedEvent",
        "NotesPublishedEvent", "PublicationRolledBackEvent",
    ):
        entry = release["catalog"][f"{NOTES}:{name}"]
        assert entry["organization"] == "address"
        assert entry["pairs"] == []
        expected = {"item_id", "item_title", "note_id", "editor_id", "editor_name"} if name == "NoteEditedEvent" else set()
        assert set(entry["payload"]["properties"]) == expected
    assert set(release["receivers"]) == {"/events/invitation-accepted"}
    journal = project(exports["maxitor-plugin-event-log"], "1.0.0")
    assert journal["capture"] and not journal["events"]
    assert set(journal["receivers"]) == {"/events/organization"}
    event = release["catalog"][f"{NOTES}:ItemRenamedEvent"]
    assert event["organization"] == "address"
    assert set(event["payload"]["required"]) == {"item_id", "old_title", "new_title"}
    assert event["payload"]["properties"]["old_title"]["type"] == "string"
    assert set(event["payload"]["properties"]) == set(event["payload"]["required"])
    core = project(exports["maxitor"], "4.23.0")
    assert core["events"]["core:InvitationAcceptedEvent"]["pairs"] == [{"channel": "business", "level": "info"}]
    assert core["catalog"]["core:InvitationAcceptedEvent"]["organization"] == "organization_id"
    assert "core:SignedInEvent" not in core["catalog"]


def _fixture(program: str) -> dict[str, Any]:
    result = subprocess.run([sys.executable, "-c", program], cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True)
    document = json.loads(result.stdout)
    check_graph(document)
    return document


ADAPTER = """
import json
from aoa.action_machine.auth import NoAuthCoordinator
from aoa.action_machine.context import Context
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.fastapi import FastApiAdapter
from maxitor_notes.actions.add_item_action import AddItemAction
from maxitor_plugin_sdk.events.export import export_graph
adapter = FastApiAdapter(machine=ActionProductMachine(), auth_coordinator=NoAuthCoordinator(context=Context()))
adapter.post('/p/observer/api/{organization}/events/receive', AddItemAction)
def export(events):
    return export_graph(adapter.machine.graph_coordinator, writer='org.observer', events=events, adapter=adapter,
                        prefix='/p/observer/api/{organization}', capture=True)
"""


def test_real_adapter_and_per_declaration_pairs() -> None:
    from maxitor_plugin_sdk.events.projection import project

    graph = _fixture(ADAPTER + """
send = {'event': 'ItemAddedEvent', 'channels': ['business'], 'levels': ['info']}
receive = {'from': 'core', 'events': ['Accepted', 'Sent'], 'channels': 'any', 'levels': ['info'], 'receiver': '/events/receive'}
print(json.dumps(export({'sends': [send, dict(send, channels=['security'], levels=['warning'])],
                         'receives': [receive, dict(receive, events='any')]})))
""")
    contract = project(graph, "1.0.0")
    assert contract["capture"]
    assert contract["events"]["org.observer:ItemAddedEvent"]["pairs"] == [
        {"channel": "business", "level": "info"}, {"channel": "security", "level": "warning"},
    ]
    receiver = contract["receivers"]["/events/receive"]
    assert receiver["action"].endswith(".AddItemAction")
    assert receiver["roles"] == ["maxitor_plugin_sdk.roles.MemberRole"]
    assert receiver["route"] == "/p/observer/api/{organization}/events/receive"
    assert receiver["envelope"]["properties"]["title"]["maxLength"] == 200
    assert {item["event"] for item in receiver["subscriptions"]} == {"Accepted", "Sent", "any"}
    assert all(item["channels"] == "any" for item in receiver["subscriptions"])
    assert not any(node["id"].startswith("maxitor.core.") for node in graph["nodes"])


def test_journal_has_no_ordinary_writer() -> None:
    from maxitor_plugin_sdk.events.projection import project

    graph = _fixture(ADAPTER + """
print(json.dumps(export({'journal': {'scope': 'organization', 'receiver': '/events/receive'}})))
""")
    assert project(graph, "1.0.0")["receivers"]["/events/receive"]["subscriptions"] == [{"scope": "organization"}]
    edge, = [item for item in graph["edges"] if item["type"] == "subscribes"]
    assert not edge["is_dag"] and edge["relationship"] == "Association"


@pytest.mark.parametrize(("program", "reason"), [
    ("export({'sends': [{'event': 'MissingEvent', 'channels': ['business'], 'levels': ['info']}]})", "MissingEvent"),
    ("export({'journal': {'receiver': '/missing', 'scope': 'organization'}})", "/missing"),
    ("export({'sends': [{'event': 'ItemAddedEvent', 'organization_field': 'title', 'channels': ['business'], 'levels': ['info']}]})", "organization_field"),
    ("""from maxitor_notes import events
events.ItemRenamedEvent.__name__ = 'ItemAddedEvent'
export({})""", "ambiguous"),
])
def test_inconsistent_declarations_fail_at_export(program: str, reason: str) -> None:
    result = subprocess.run([sys.executable, "-c", ADAPTER + program], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0 and "ValueError" in result.stderr and reason in result.stderr, result.stderr


@pytest.mark.parametrize("sdk,requires,reason", [
    (2, ">=2.2,<3", "missing event-contract.json"),
    (2, "<2", "SDK requirement"),
    (1, "<2", "sdk"),
])
def test_format6_wheel_needs_sdk2_evidence_even_without_events(sdk: int, requires: str, reason: str) -> None:
    from maxitor_plugin_sdk.events.catalog import plugin_evidence

    passport = {
        "passport": 6, "id": "org.team.digest", "name": "summary", "sdk": sdk, "version": "1.0.0",
        "title": "Digest", "description": "Daily digest.", "requires": {"maxitor": ">=4.25,<5"},
        "backend": {"app": "digest.app:create_app"},
        "frontend": {"source": "digest/web", "navigation": "digest/navigation.yaml"},
    }
    path = "digest/maxitor-plugin.yaml"
    metadata = f"Name: daily-views\nVersion: 1.0.0\nRequires-Dist: maxitor-plugin-sdk{requires}\n"
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(path, yaml.safe_dump(passport))
        archive.writestr("daily_views-1.0.0.dist-info/METADATA", metadata)
    with ZipFile(data) as archive, pytest.raises(ValueError, match=reason):
        plugin_evidence(archive, path)


@pytest.fixture(scope="module")
def wheels(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("wheels")
    result = {}
    for package in ("maxitor", "maxitor-plugin-template", "maxitor-plugin-event-log", "maxitor-plugin-dashboard", *DIAGRAMS):
        subprocess.run(["uv", "build", "--package", package, "--out-dir", str(out)], cwd=ROOT, check=True)
        wheel, = out.glob(f"{package.replace('-', '_')}-*.whl")
        result[package] = wheel
    return result


@pytest.mark.parametrize(("package", "member"), [
    ("maxitor", "maxitor/core/event-contract.json"),
    ("maxitor-plugin-template", "maxitor_notes/event-contract.json"),
    ("maxitor-plugin-event-log", "maxitor_event_log/event-contract.json"),
    ("maxitor-plugin-dashboard", "maxitor_dashboard/event-contract.json"),
    *((name, f"{module}/event-contract.json") for name, module in DIAGRAMS.items()),
])
def test_built_wheel_matches_graph_and_detects_drift(
    package: str, member: str, exports: dict[str, dict[str, Any]], wheels: dict[str, Path]
) -> None:
    from maxitor_plugin_sdk.events.projection import canonical, project

    sdist, = wheels[package].parent.glob(f"{package.replace('-', '_')}-*.tar.gz")
    with tarfile.open(sdist) as source:
        paths = source.getnames()
        assert not [path for path in paths if set(path.split("/")) & {"node_modules", ".next", "_web"}][:3]
        evidence, = [path for path in paths if path.endswith("/" + member)]
        stream = source.extractfile(evidence)
        assert stream is not None
        archived = stream.read()
    with ZipFile(wheels[package]) as archive:
        assert not [path for path in archive.namelist() if "/_web/" in path][:3]
        assert [path for path in archive.namelist() if path.endswith("event-contract.json")] == [member]
        data = archive.read(member)
    version = tomllib.loads((ROOT / "packages" / package / "pyproject.toml").read_text())["project"]["version"]
    graph = exports[package]
    assert data == archived == canonical(project(graph, version))
    assert json.loads(data)["graph_version"] == "2.1"
    altered = {**graph, "event_source": {**graph["event_source"], "capture": not graph["event_source"]["capture"]}}
    assert json.loads(data)["graph_sha256"] != project(altered, version)["graph_sha256"]


def test_base_install_validates_graph_without_sdk(tmp_path: Path, wheels: dict[str, Path], exports: dict[str, dict[str, Any]]) -> None:
    venv = tmp_path / "base"
    subprocess.run(["uv", "venv", str(venv)], check=True)
    python = venv / "bin/python"
    subprocess.run(["uv", "pip", "install", "--python", str(python), str(wheels["maxitor"])], check=True)
    subprocess.run([str(python), "-I", "-c", "import importlib.util as u\nassert u.find_spec('maxitor_plugin_sdk') is None"], check=True)
    graph = tmp_path / "copy.json"
    graph.write_text(json.dumps(exports["maxitor-plugin-template"]))
    subprocess.run([str(venv / "bin/graph-builder"), "validate", str(graph)], cwd=tmp_path, check=True)


def test_a_release_keeps_its_own_contract_when_the_writer_changes() -> None:
    from maxitor_plugin_sdk.compat import event_refusals
    from maxitor_plugin_sdk.events.projection import canonical, project

    graph = _fixture(ADAPTER + """
print(json.dumps(export({"sends": [{"event": "ItemRenamedEvent", "channels": ["business"], "levels": ["info"]}]})))
""")
    original = project(graph, "1.0.0")
    frozen = canonical(original)
    event = next(n for n in graph["nodes"] if n["label"] == "ItemRenamedEvent")
    schema = event["properties"]["payload"]
    schema["properties"]["revision"] = {"type": "integer"}
    assert canonical(original) == frozen
    assert event_refusals(original, project(graph, "1.1.0")) == ()
    del schema["properties"]["old_title"]
    schema["required"].remove("old_title")
    refusal, = event_refusals(original, project(graph, "1.1.0"))
    assert "org.observer:ItemRenamedEvent.old_title" in refusal.message


def test_grouped_optional_rule_survives_the_wheel_as_one_declaration() -> None:
    from hashlib import sha256

    from maxitor_plugin_sdk.checks import passport_problems
    from maxitor_plugin_sdk.events.catalog import review_wheel, verify_digest
    from maxitor_plugin_sdk.events.envelope import EVENTS_ROLE
    from maxitor_plugin_sdk.events.projection import canonical
    from maxitor_plugin_sdk.events.received_event import ReceivedEvent
    from maxitor_plugin_sdk.events.subscription import review_subscriptions
    from pydantic import BaseModel, ConfigDict

    class Change(BaseModel):
        model_config = ConfigDict(extra="forbid")
        number: int

    writer, identity, path = "org.stock.inventory", "org.orders.summary", "/events/stock"
    filters = {"channels": ["business"], "levels": ["info"]}
    rules = [{"from": writer, "events": names, "receiver": path, **filters}
             for names in (["Added", "Renamed"], ["Reordered"])]
    doc = {
        "passport": 6, "sdk": 2, "name": "summary", "id": identity, "title": "Stock", "description": "Stock levels",
        "version": "1.0.0", "requires": {"maxitor": ">=4.25,<5"}, "backend": {"app": "summary.app:build"},
        "frontend": {"source": "summary/web", "navigation": "summary/navigation.yaml"},
        "dependencies": [{"id": writer, "optional": True, "name": "stock", "version": ">=1"},
                         {"extension": "events", "version": ">=1"}],
        "events": {"receives": rules},
    }
    binding = {
        "action": "summary.RecordAction", "path": path, "route": "/p/summary/api/{organization}" + path,
        "roles": [EVENTS_ROLE], "envelope": ReceivedEvent[Change].model_json_schema(),
        "subscriptions": [{"writer": writer, "event": name, **filters} for rule in rules for name in rule["events"]],
    }
    contract = {"version": "1.0.0", "producer": identity, "graph_version": "2.1", "graph_sha256": "a" * 64,
                "events": {}, "capture": False, "catalog": {}, "receivers": {path: binding}}
    member = "summary/maxitor-plugin.yaml"
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(member, yaml.safe_dump(json.loads(canonical(doc))))
        archive.writestr("summary/event-contract.json", canonical(contract))
        archive.writestr("summary-1.0.0.dist-info/METADATA",
                         "Name: summary\nVersion: 1.0.0\nRequires-Dist: maxitor-plugin-sdk>=2.2,<3\n")
    raw = buffer.getvalue()
    digest = sha256(raw).hexdigest()
    verify_digest(raw, digest)
    with pytest.raises(ValueError, match="digest"):
        verify_digest(raw + b"drift", digest)
    with ZipFile(buffer) as archive:
        wheel = review_wheel(archive, member)
    assert not passport_problems(wheel.passport)
    assert wheel.passport["events"]["receives"] == rules and wheel.contract == contract
    assert wheel.contract is not None
    result = review_subscriptions(wheel.passport, wheel.contract["receivers"], ())
    assert [(r.ordinal, r.receiver, r.status) for r in result] == [(0, path, "pending"), (1, path, "pending")]
