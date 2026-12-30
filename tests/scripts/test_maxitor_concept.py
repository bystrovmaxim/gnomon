"""Verify the standalone concept without loading its AOA classes into the test process."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from maxitor.graph_builder.config import read_config

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "specs/059-maxitor-concept/model"


@pytest.fixture(scope="module")
def concept_graph() -> dict[str, Any]:
    """Inspect the current declarations even before the saved graph is refreshed."""
    output = subprocess.check_output([sys.executable, MODEL / "build_graph.py"], cwd=ROOT)
    return json.loads(output)


def test_vocabulary_uses_the_registered_concept_exporter() -> None:
    graphs = read_config(ROOT / "graph-builder.toml")
    matches = [graph for graph in graphs if graph.name == "maxitor-concept"]
    assert len(matches) == 1
    concept = matches[0]
    assert concept.cwd == ROOT
    assert concept.build == "uv run --extra dev python specs/059-maxitor-concept/model/build_graph.py"
    assert concept.file == MODEL / "graph.json"


def test_vocabulary_exports_each_concept_class_once(concept_graph: dict[str, Any]) -> None:
    """A missing import must fail even when the remaining graph is internally consistent."""
    kinds = {
        "BaseDomain": "Domain",
        "BaseStorage": "Resource",
        "BaseCoreEntity": "Entity",
        "BaseSpecEntity": "Entity",
        "BaseEnumEntity": "Entity",
    }
    declared = []
    for path in MODEL.rglob("*.py"):
        module = ".".join(path.relative_to(MODEL).with_suffix("").parts)
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    if isinstance(base, ast.Name) and base.id in kinds:
                        declared.append((kinds[base.id], node.name, f"{module}.{node.name}"))

    exported = [
        (node["type"], node["label"], node["id"]) for node in concept_graph["nodes"] if node["type"] in kinds.values()
    ]
    assert len(exported) == len({(kind, label) for kind, label, _ in exported})
    assert sorted(exported) == sorted(declared)


def test_vocabulary_only_contains_the_concept_and_aoa(concept_graph: dict[str, Any]) -> None:
    """AOA contributes its application, roles and contract stubs to the empty service."""
    roots = {
        node["id"]
        for node in concept_graph["nodes"]
        if node["type"] in {"Entity", "Domain", "Resource"} and node["id"].startswith(("domains.", "storage."))
    }
    foreign = [
        node["id"]
        for node in concept_graph["nodes"]
        if not node["id"].startswith("aoa.action_machine.") and node["id"].partition(":")[0] not in roots
    ]
    assert not foreign


def test_vocabulary_uses_flat_boundaries(concept_graph: dict[str, Any]) -> None:
    labels = {node["id"]: node["label"] for node in concept_graph["nodes"]}
    fields = {
        (labels[edge["source_id"]], edge["properties"]["field_name"]): labels[edge["target_id"]]
        for edge in concept_graph["edges"]
        if edge["type"] in {"entity_field", "entity_relation"}
    }
    assert "EnterpriseCoreEntity" not in labels.values()
    retired = {"enterprise", "enterprises", "granted_enterprises", "owned_enterprises"}
    assert not retired.intersection(field for _, field in fields)
    boundary = "BoundaryCoreEntity"
    assert fields["OrganizationCoreEntity", "boundaries"] == boundary
    assert fields["UserCoreEntity", "granted_boundaries"] == boundary
    assert fields["UserCoreEntity", "owned_boundaries"] == boundary
    for source in ("SoftwareSystemCoreEntity", "ContainerCoreEntity", "InitiativeCoreEntity", "StoryMapCoreEntity"):
        assert fields[source, "boundary"] == boundary
    boundary_fields = {field for owner, field in fields if owner == boundary}
    assert boundary_fields.isdisjoint({"kind", "type", "parent", "parent_id", "parent_boundary"})
    assert all(fields[boundary, field] != boundary for field in boundary_fields)
