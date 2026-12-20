# packages/maxitor/maxitor-web/tests/test_plugin_check.py
"""``maxitor plugin check``: the template fits the core it names; each kind of misfit is refused and named."""

from __future__ import annotations

import importlib
import json
import re
import shutil
import socket
import sys
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from maxitor.web import launch
from maxitor.web.plugin_check import check, main

INSTALLED = version("maxitor")

TEMPLATE = Path(__file__).resolve().parents[3] / "maxitor-plugin-template"
#: The template's version, as its passport says it: the refusals name it.
VERSION = yaml.safe_load((TEMPLATE / "src" / "maxitor_notes" / "maxitor-plugin.yaml").read_text(encoding="utf-8"))[
    "version"
]
PACKAGE = Path("src/maxitor_notes")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.syspath_prepend(str(TEMPLATE.parent / "maxitor-plugin-sdk/tests"))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_: pytest.fail("network"))
    return importlib.import_module("extension_wheels")


def target(folder, number, passport=None):
    wheels = importlib.import_module("extension_wheels")
    path = folder / f"maxitor-{number}-py3-none-any.whl"
    path.write_bytes(wheels.core(number, passport=passport or wheels.CORE_V2, catalog=None))
    return path


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """A copy of the plugin template's package and pyproject.toml."""
    root = tmp_path / "plugin"
    shutil.copytree(TEMPLATE / PACKAGE, root / PACKAGE, ignore=shutil.ignore_patterns("_web", "__pycache__"))
    for name in ("pyproject.toml", "graph.json"):
        shutil.copy(TEMPLATE / name, root / name)
    return root


def edit(plugin: Path, name: str, key: str, value: object) -> None:
    path = plugin / PACKAGE / name
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document[key] = value
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def check_notes(plugin: Path, core: str, wheel: Path | None = None) -> list[str]:
    return check(plugin, core, core_wheel=wheel, extensions=["events=1.4.0"])


def legacy_passport(plugin: Path) -> None:
    """Use a format 4 project without the format 5 event declaration."""
    path = plugin / PACKAGE / "maxitor-plugin.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document.update(passport=4, sdk=1, dependencies=[])
    del document["events"]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def test_the_template_fits_maxitor_4(plugin: Path) -> None:
    assert check_notes(plugin, "4.23.0", target(plugin, "4.23.0")) == []


OPTIONAL = {"id": "org.team.inventory", "name": "catalog", "version": ">=1,<2", "optional": True}


def _format6(plugin, edge):
    legacy_passport(plugin)
    path = plugin / PACKAGE / "maxitor-plugin.yaml"
    data = yaml.safe_load(path.read_bytes())
    data.update(passport=6, sdk=2, id="org.team.digest", name="summary", dependencies=[edge])
    path.write_text(yaml.safe_dump(data))
    graph = {"schema_version": "2.1", "event_source": {"writer": data["id"], "capture": False}, "edges": [], "nodes": []}
    (plugin / "graph.json").write_text(json.dumps(graph))
    return data


def test_format6_cli_offline_without_a_provider(plugin, capsys):
    source = {"pip": "team-stock", "index": "https://example.invalid/simple"}
    _format6(plugin, OPTIONAL | {"source": source})
    assert main([str(plugin), "--core", INSTALLED]) == 0
    assert f"the plugin fits maxitor {INSTALLED}" in capsys.readouterr().out
    [reason] = check(plugin, "4.24.0", core_wheel=target(plugin, "4.24.0"))
    assert reason.startswith("format:") and "format 6" in reason
    required = {"id": OPTIONAL["id"], "version": ">=1", "source": source, "optional": False}
    edit(plugin, "maxitor-plugin.yaml", "dependencies", [required])
    [reason] = check(plugin, INSTALLED)
    assert "not installed" in reason


def test_format6_source_can_be_checked_before_exporting_a_graph(plugin):
    _format6(plugin, OPTIONAL)
    (plugin / "graph.json").unlink()
    assert check(plugin, INSTALLED) == []
    (plugin / "graph.json").write_text("{}")
    assert "graph.json" in check(plugin, INSTALLED)[0]


def test_format6_catalog_identifies_distribution_without_selecting_it(plugin, offline):
    data = _format6(plugin, OPTIONAL)
    provider = data | {
        "passport": 4, "sdk": 1, "id": OPTIONAL["id"], "name": "catalog", "version": "1.0.0",
        "dependencies": [{"extension": "unavailable", "version": ">=1"}],
    }
    metadata = b"Metadata-Version: 2.1\nName: Store.Tools\nVersion: 1.0.0\nRequires-Dist: maxitor-plugin-sdk<2\n"
    raw = offline.wheel("Store.Tools", "1.0.0", {"provider/maxitor-plugin.yaml": yaml.safe_dump(provider).encode()},
                        {"store_tools-1.0.0.dist-info/METADATA": metadata})
    (plugin / "provider.whl").write_bytes(raw)
    item = {"id": provider["id"], "version": provider["version"], "wheel": "provider.whl", "sha256": sha256(raw).hexdigest()}
    catalog = plugin / "catalog.json"
    catalog.write_text(json.dumps({"releases": [item]}))
    assert check(plugin, INSTALLED, event_catalogs=[catalog]) == []
    (plugin / "pyproject.toml").write_text(
        f'[project]\nname = "digest"\nversion = "{VERSION}"\ndependencies = ["maxitor-plugin-sdk>=2.2,<3", "store_tools"]'
    )
    assert check(plugin, INSTALLED) == []
    [reason] = check(plugin, INSTALLED, event_catalogs=[catalog])
    assert "installed separately" in reason and provider["id"] in reason
    (plugin / "pyproject.toml").write_text(
        f'[project]\nname = "digest"\nversion = "{VERSION}"\ndependencies = ["maxitor-plugin-sdk>=2.2,<3"]'
    )
    edit(plugin, "maxitor-plugin.yaml", "dependencies", [
        {"id": provider["id"], "version": ">=1", "source": {"pip": "something-else"}},
    ])
    nav_path = plugin / PACKAGE / "navigation.yaml"
    navigation = yaml.safe_load(nav_path.read_bytes())
    navigation["nodes"][0]["attach"] = "different:item"
    nav_path.write_text(yaml.safe_dump(navigation))
    assert any("different" in problem for problem in check(plugin, INSTALLED, event_catalogs=[catalog]))


@pytest.mark.parametrize("core", ["3.29.0", "4.12.0", "4.22.99", "5.0.0"])
def test_a_core_outside_the_range_is_refused(plugin: Path, core: str) -> None:
    assert check_notes(plugin, core, target(plugin, core)) == [
        f"core_range: io.github.bystrovmaxim.notes {VERSION} needs maxitor >=4.23,<5; this core is maxitor {core}",
        f"event_contract: io.github.bystrovmaxim.notes {VERSION} events: from: missing core in range <5,>=4.23",
    ]


def test_a_format_the_core_does_not_read_is_refused(plugin: Path) -> None:
    edit(plugin, "navigation.yaml", "navigation", 5)
    problems = check_notes(plugin, "4.23.0", target(plugin, "4.23.0"))
    assert problems == [
        "navigation.yaml: navigation format 5 is not read; write format 4, the tree with the way each node opens"
    ]


def test_a_foreign_sdk_major_is_refused(plugin: Path) -> None:
    legacy_passport(plugin)
    edit(plugin, "maxitor-plugin.yaml", "sdk", 3)
    assert check_notes(plugin, "4.23.0", target(plugin, "4.23.0")) == [
        f"sdk_major: io.github.bystrovmaxim.notes {VERSION} is built with SDK 3; maxitor 4.23.0 is built with SDK 2"
    ]


def test_a_domain_without_events_is_refused(plugin: Path) -> None:
    domain = plugin / PACKAGE / "notes_domain.py"
    text = domain.read_text(encoding="utf-8")
    without = re.sub(r"\n    events = \(.*?\n    \)\n", "\n", text, flags=re.S)
    assert without != text, "the template's domain lists its events"
    domain.write_text(without, encoding="utf-8")
    assert check_notes(plugin, "4.23.0", target(plugin, "4.23.0")) == [
        "maxitor_notes/notes_domain.py: the domain NotesDomain declares no events"
    ]


def test_the_command_exits_with_the_check(
    plugin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["maxitor", "plugin", "check", str(plugin), "--extension", "events=1.4.0", "--core", "4.23.0", "--core-wheel", str(target(plugin, "4.23.0"))],
    )
    with pytest.raises(SystemExit) as fits:
        launch.main()
    assert fits.value.code == 0 and "the plugin fits maxitor 4.23.0" in capsys.readouterr().out
    monkeypatch.setattr(
        sys,
        "argv",
        ["maxitor", "plugin", "check", str(plugin), "--extension", "events=1.4.0", "--core", "5.0.0", "--core-wheel", str(target(plugin, "5.0.0"))],
    )
    with pytest.raises(SystemExit) as refused:
        launch.main()
    assert refused.value.code == 1 and "core_range:" in capsys.readouterr().out


def dependent(plugin):
    legacy_passport(plugin)
    edit(
        plugin,
        "maxitor-plugin.yaml",
        "dependencies",
        [
            {"extension": "probe", "version": ">=1.0,<2"},
            {"extension": "probe_aux", "version": ">=2.0,<3"},
        ],
    )


@pytest.mark.parametrize(
    ("releases", "message"),
    [
        (["probe=1.1.0", "probe_aux=2.1.0"], ""),
        (["probe=1.1.0"], "extension_missing"),
        (["probe=2.0.0", "probe_aux=2.1.0"], "extension_range"),
    ],
)
def test_simulated_inventory(plugin, releases, message, capsys):
    dependent(plugin)
    args = [str(plugin), "--core", INSTALLED]
    for item in releases:
        args.extend(["--extension", item])
    assert main(args) == int(bool(message))
    out = capsys.readouterr().out
    assert message in out
    if message == "extension_missing":
        assert "probe_aux >=2.0,<3" in out and "missing" in out
    if message == "extension_range":
        assert "probe >=1.0,<2" in out and "2.0.0" in out


def test_target_wheel_without_catalog_and_explicit_precedence(plugin, offline, capsys):
    assert not check_notes(plugin, INSTALLED)
    legacy_passport(plugin)
    edit(plugin, "maxitor-plugin.yaml", "requires", {"maxitor": ">=4,<5"})
    assert not check(plugin, INSTALLED)
    old = target(plugin, "4.7.0", offline.CORE_470)
    with pytest.raises(ValueError, match="format 2"):
        check(plugin, "4.7.0", core_wheel=old)
    limited = target(plugin, "4.7.0", offline.CORE_V2.replace(b"navigation: [3, 4]", b"navigation: [3]"))
    (refusal,) = check(plugin, "4.7.0", core_wheel=limited)
    assert "navigation in format 4" in refusal and "4.7.0" in refusal
    assert main([str(plugin), "--core", "4.7.0"]) == 2
    err = capsys.readouterr().err
    assert "4.7.0" in err and INSTALLED in err and "--core-wheel" in err
    edit(plugin, "maxitor-plugin.yaml", "dependencies", [{"extension": "probe", "version": ">=1"}])
    for number in ("4.21.1", INSTALLED):
        assert (
            main(
                [
                    str(plugin),
                    "--core",
                    number,
                    "--core-wheel",
                    str(target(plugin, number, offline.CORE_V2.replace(b"[3, 4, 5]", b"[3]"))),
                    "--extension",
                    "probe=1.1.0",
                ]
            )
            == 1
        )
        out = capsys.readouterr().out
        assert (
            "format:" in out
            and "plugin-passport in format 4" in out
            and number in out
            and "extension_missing" not in out
        )
    for path in (old, plugin / "missing.whl", plugin / "pyproject.toml"):
        assert main([str(plugin), "--core", INSTALLED, "--core-wheel", str(path)]) == 1


@pytest.mark.parametrize("item", ["probe=1.0.0", "BAD=1.0.0", "other=abc", "missing", "maxitor=1.0.0"])
def test_malformed_or_duplicate_arguments(plugin, item):
    assert main([str(plugin), "--core", INSTALLED, "--extension", "probe=1.0.0", "--extension", item]) == 2


def test_deferred_subscription_is_a_diagnostic_and_never_a_check_error(plugin, capsys):
    from maxitor_plugin_sdk.events.envelope import EVENTS_ROLE
    from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent

    data = _format6(plugin, OPTIONAL)
    receiver = "/events/inventory"
    rule = {"from": OPTIONAL["id"], "receiver": receiver, "events": "any", "channels": "any", "levels": "any"}
    edit(plugin, "maxitor-plugin.yaml", "events", {"receives": [rule]})
    edit(plugin, "maxitor-plugin.yaml", "dependencies", [OPTIONAL, {"extension": "events", "version": ">=1"}])
    address = plugin / PACKAGE / "event-contract.json"
    binding = {
        "path": receiver, "route": "/p/summary/api/{organization}" + receiver,
        "roles": [EVENTS_ROLE], "action": "summary.ReceiveAction", "envelope": ReceivedAnyEvent.model_json_schema(),
        "subscriptions": [{"writer": OPTIONAL["id"], "event": "any", "channels": "any", "levels": "any"}],
    }
    evidence = {
        "graph_version": "2.1", "graph_sha256": "f" * 64, "capture": False, "producer": data["id"],
        "version": data["version"], "events": {}, "catalog": {}, "receivers": {receiver: binding},
    }
    address.write_text(json.dumps(evidence))
    args = [str(plugin), "--core", INSTALLED, "--extension", "events=1.4.0"]
    assert check(plugin, INSTALLED, extensions=["events=1.4.0"]) == []
    assert main(args) == 0
    output = capsys.readouterr().out
    assert "pending" in output and receiver in output and OPTIONAL["id"] in output
    binding["roles"] = ["summary.AdminRole"]
    address.write_text(json.dumps(evidence))
    assert main(args) == 1
    assert "EventsRole" in capsys.readouterr().out


def _reference_project(plugin, *, required=False, sdk=">=2.4,<3", extra=""):
    shutil.copy(TEMPLATE / PACKAGE / "maxitor-plugin.yaml", plugin / PACKAGE)
    edge = {"id": OPTIONAL["id"], "version": ">=1,<2", "source": {"pip": "team-stock"}} if required else OPTIONAL
    data = _format6(plugin, edge)
    use = {"owner": edge["id"], "target": "item", "source": "task", "relation": "attachment"}
    data.update(passport=7, references={"version": 1, "uses": [use]})
    (plugin / PACKAGE / "maxitor-plugin.yaml").write_text(yaml.safe_dump(data))
    (plugin / "pyproject.toml").write_text(
        f'[project]\nname = "digest"\nversion = "{VERSION}"\ndependencies = ["maxitor-plugin-sdk{sdk}"{extra}]'
    )
    return data


def _reference_owner(plugin, offline, data, *, target_type="item", sdk=">=2.4,<3", storage=True):
    owner = data | {
        "id": OPTIONAL["id"], "name": OPTIONAL["name"], "version": "1.0.0", "dependencies": [],
        "backend": {"app": "stock.app:create_app"}, "database": {"schema": "stock/schema.yaml"},
        "frontend": {"source": "stock/web", "navigation": "stock/navigation.yaml"},
        "references": {"version": 1, "targets": [target_type]},
    }
    projection = {
        "graph_version": "2.1", "graph_sha256": "f" * 64, "capture": False, "producer": owner["id"],
        "version": owner["version"], "events": {}, "catalog": {}, "receivers": {},
    }
    files = {
        "stock/maxitor-plugin.yaml": yaml.safe_dump(owner).encode(),
        "stock/event-contract.json": json.dumps(projection).encode(),
        "stock/__init__.py": b"raise AssertionError('owner imported')",
    }
    if storage:
        files["stock/schema.yaml"] = (plugin / PACKAGE / "schema.yaml").read_bytes()
    metadata = (
        "Metadata-Version: 2.1\nName: team-stock\nVersion: 1.0.0\n"
        f"Requires-Dist: maxitor-plugin-sdk{sdk}\n\n"
    )
    path = plugin / f"{target_type}.whl"
    path.write_bytes(offline.wheel("team-stock", "1.0.0", files, {"team_stock-1.0.0.dist-info/METADATA": metadata.encode()}))
    return path


def test_reference_owner_is_unchecked_without_evidence_and_never_granted_by_cli(plugin, offline, capsys):
    data = _reference_project(plugin)
    args = [str(plugin), "--core", INSTALLED]
    assert main(args) == 0
    message = capsys.readouterr().out
    assert "unchecked" in message and OPTIONAL["id"] in message and "attachment" in message
    path = _reference_owner(plugin, offline, data)
    assert main([*args, "--reference-owner", str(path)]) == 0
    message = capsys.readouterr().out
    assert "item: compatible" in message and "granted" not in message
    assert "stock" not in sys.modules


@pytest.mark.parametrize("required", [False, True])
def test_reference_owner_must_publish_the_requested_type_only_for_required_edges(plugin, offline, capsys, required):
    data = _reference_project(plugin, required=required)
    args = [str(plugin), "--core", INSTALLED, "--reference-owner"]
    wrong = _reference_owner(plugin, offline, data, target_type="product")
    assert main([*args, str(wrong)]) == int(required)
    message = capsys.readouterr().out
    assert "item: incompatible" in message and OPTIONAL["id"] in message
    assert ("optional use inactive" in message) is not required
    correct = _reference_owner(plugin, offline, data)
    assert check(plugin, INSTALLED, reference_owners=[correct]) == []


@pytest.mark.parametrize("required", [False, True])
def test_reference_owner_must_support_the_chosen_core(plugin, offline, capsys, required):
    data = _reference_project(plugin, required=required)
    path = _reference_owner(plugin, offline, data | {"requires": {"maxitor": ">=999"}})
    assert main([str(plugin), "--core", INSTALLED, "--reference-owner", str(path)]) == int(required)
    message = capsys.readouterr().out
    assert "item: incompatible" in message and "item: compatible" not in message
    if required:
        assert "core_range:" in message and "optional use inactive" not in message
    else:
        assert "item: incompatible (optional use inactive)" in message


@pytest.mark.parametrize("format_number", [6, 7])
def test_reference_owner_cannot_satisfy_an_unrelated_required_dependency(plugin, offline, capsys, format_number):
    data = _reference_project(plugin, required=True)
    path = _reference_owner(plugin, offline, data)
    data["passport"] = format_number
    if format_number == 7:
        data["references"] = {"version": 1, "targets": ["task"]}
    else:
        del data["references"]
    (plugin / PACKAGE / "maxitor-plugin.yaml").write_text(yaml.safe_dump(data))
    assert main([str(plugin), "--core", INSTALLED, "--reference-owner", str(path)]) == 1
    message = capsys.readouterr().out
    assert "not installed" in message and OPTIONAL["id"] in message


def test_reference_evidence_rejects_old_sdk_invalid_storage_and_conflicting_wheels(plugin, offline, capsys):
    data = _reference_project(plugin, sdk=">=2.3,<3")
    assert any("2.4" in problem for problem in check(plugin, INSTALLED))
    data = _reference_project(plugin)
    args = [str(plugin), "--core", INSTALLED, "--reference-owner"]
    for path in (plugin / "missing.whl", _reference_owner(plugin, offline, data, sdk=">=2.3,<3")):
        assert main([*args, str(path)]) == 1
        assert capsys.readouterr().err
    empty = _reference_owner(plugin, offline, data, storage=False)
    assert main([*args, str(empty)]) == 1
    assert "schema" in capsys.readouterr().err
    first = _reference_owner(plugin, offline, data)
    second = _reference_owner(plugin, offline, data, target_type="product")
    assert main([*args, str(first), "--reference-owner", str(second)]) == 1
    assert "digest" in capsys.readouterr().err
    _reference_project(plugin, extra=', "team_stock"')
    assert any("installed separately" in reason for reason in check(plugin, INSTALLED, reference_owners=[first]))
