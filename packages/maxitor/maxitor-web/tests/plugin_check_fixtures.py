"""Local Maxitor wheels and independent projects for the offline author checks."""

from __future__ import annotations

import importlib
import json
import shutil
import socket
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from maxitor.web.plugin_check import check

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
    if passport is None:
        # Vary only the version for range tests. Older readers are supplied explicitly.
        core = TEMPLATE.parent / "maxitor/maxitor-core/maxitor/core/maxitor-core.yaml"
        passport = yaml.safe_dump(yaml.safe_load(core.read_bytes()), sort_keys=False).encode()
    path.write_bytes(wheels.core(number, passport=passport, catalog=None))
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
    """Restore the pre-reference compatibility range and remove later declarations."""
    path = plugin / PACKAGE / "maxitor-plugin.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document.update(passport=4, sdk=1, dependencies=[])
    document["requires"]["maxitor"] = ">=4.23,<5"
    del document["events"], document["references"]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


OPTIONAL = {"id": "org.team.inventory", "name": "catalog", "version": ">=1,<2", "optional": True}


def format6(plugin, edge):
    legacy_passport(plugin)
    path = plugin / PACKAGE / "maxitor-plugin.yaml"
    data = yaml.safe_load(path.read_bytes())
    data.update(passport=6, sdk=2, id="org.team.digest", name="summary", dependencies=[edge])
    path.write_text(yaml.safe_dump(data))
    graph = {"schema_version": "2.1", "event_source": {"writer": data["id"], "capture": False}, "edges": [], "nodes": []}
    (plugin / "graph.json").write_text(json.dumps(graph))
    return data


def format6_catalog(plugin, offline):
    """A provider whose own extension is deliberately unavailable in this environment."""
    data = format6(plugin, OPTIONAL)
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
    return provider, catalog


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


def reference_project(plugin, *, required=False, sdk=">=2.4,<3", extra=""):
    shutil.copy(TEMPLATE / PACKAGE / "maxitor-plugin.yaml", plugin / PACKAGE)
    edge = {"id": OPTIONAL["id"], "version": ">=1,<2", "source": {"pip": "team-stock"}} if required else OPTIONAL
    data = format6(plugin, edge)
    use = {"owner": edge["id"], "target": "item", "source": "task", "relation": "attachment"}
    data["requires"]["maxitor"] = ">=4.27,<5"
    data.update(passport=7, references={"version": 1, "uses": [use]})
    (plugin / PACKAGE / "maxitor-plugin.yaml").write_text(yaml.safe_dump(data))
    (plugin / "pyproject.toml").write_text(
        f'[project]\nname = "digest"\nversion = "{VERSION}"\ndependencies = ["maxitor-plugin-sdk{sdk}"{extra}]'
    )
    return data


def reference_owner(plugin, offline, data, *, target_type="item", sdk=">=2.4,<3", storage=True):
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
