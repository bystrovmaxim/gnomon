"""Bind the loaded plugin to the event evidence carried by this distribution."""

import json
from importlib.metadata import distribution, version
from pathlib import Path
from typing import Any

from packaging.version import Version

from maxitor_plugin_sdk.events.catalog import read_json, verify_loaded
from maxitor_plugin_sdk.events.evidence import MEMBER
from maxitor_plugin_sdk.events.export import export_graph
from maxitor_plugin_sdk.events.projection import Document, project


def verify_plugin(adapter: Any, passport: Document, path: Path, package: str) -> Document:
    """Only editable development checkouts may use their checked-in graph instead of a wheel member."""
    release = distribution(package)
    if release.version != passport["version"]:
        raise ValueError("installed plugin version differs from passport")
    evidence = path.with_name(MEMBER)
    origin = json.loads(release.read_text("direct_url.json") or "{}")
    if not evidence.exists() and origin.get("dir_info", {}).get("editable"):
        reviewed = project(json.loads((path.parents[2] / "graph.json").read_bytes()), release.version)
    else:
        reviewed = read_json(evidence.read_bytes())
    graph = export_graph(
        adapter.machine.graph_coordinator, writer=passport["id"], events=passport.get("events", {}),
        adapter=adapter, prefix=f"/p/{passport['name']}/api/{{organization}}", capture=True,
    )
    actual = project(graph, release.version)
    verify_loaded(reviewed, actual, Version(version("maxitor-plugin-sdk")).major, passport["sdk"])
    return reviewed
