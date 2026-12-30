"""Verify the standalone concept without loading its AOA classes into the test process."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from maxitor.graph_builder.config import read_config
from maxitor.graph_builder.schemas import check_graph, graph_schema
from maxitor.graph_builder.writer import render
from maxitor.web.model.diagrams.actions.list_entities_action import ListEntitiesAction
from maxitor.web.model.diagrams.resources.duckdb_graph_storage import DUCKDB_GRAPH_CONNECTION_KEY, DuckDBGraphStorage

from aoa.action_machine.model import BaseState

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


def _entity(graph: dict[str, Any], label: str) -> dict[str, Any]:
    (entity,) = [node for node in graph["nodes"] if node["type"] == "Entity" and node["label"] == label]
    return entity


def _fields(graph: dict[str, Any], owner: str) -> dict[str, Any]:
    """Resolve scalar fields through the exporting entity, even when several share a name."""
    nodes = {node["id"]: node for node in graph["nodes"]}
    source = _entity(graph, owner)["id"]
    return {
        edge["properties"]["field_name"]: nodes[edge["target_id"]]["properties"]
        for edge in graph["edges"]
        if edge["type"] == "entity_field" and edge["source_id"] == source
    }


def _relations(graph: dict[str, Any], owner: str) -> dict[str, Any]:
    source = _entity(graph, owner)["id"]
    links = [edge for edge in graph["edges"] if edge["type"] == "entity_relation" and edge["source_id"] == source]
    by_field = {edge["properties"]["field_name"]: edge for edge in links}
    assert len(by_field) == len(links)
    return by_field


def _assert_link(
    graph: dict[str, Any],
    edge: dict[str, Any],
    target: str,
    *,
    many: bool = False,
    optional: bool = False,
    composition: bool = False,
    inverse: str | None = None,
) -> None:
    props = edge["properties"]
    assert edge["target_id"] == _entity(graph, target)["id"]
    assert props["relation_type"] == ("composition" if composition else "association")
    assert props["cardinality"] == ("many" if many else "one")
    assert props["optional"] is optional
    assert props["has_inverse"] is (inverse is not None)
    assert props.get("inverse_field") == inverse
    if inverse:
        assert props["inverse_entity_id"] == edge["target_id"]


def test_membership_function_position_starts_at_zero() -> None:
    """Protocol 2.0 omits the minimum, so exercise the actual model field in a clean process."""
    script = """
from pydantic import TypeAdapter, ValidationError
from enterprise_model import BusinessAreaCoreEntity

position = TypeAdapter(BusinessAreaCoreEntity.model_fields["position"].rebuild_annotation())
for value in (-1, 0, 1):
    try:
        print(position.validate_python(value))
    except ValidationError as error:
        print(error.errors()[0]["type"])
"""
    results = subprocess.check_output([sys.executable, "-c", script], cwd=MODEL, text=True)
    assert results.splitlines() == ["greater_than_equal", "0", "1"]


def test_membership_business_function_belongs_to_one_boundary(concept_graph: dict[str, Any]) -> None:
    fields = _fields(concept_graph, "BusinessAreaCoreEntity")
    assert fields["name"]["field_type"] == "str"
    assert fields["position"]["field_type"] == "int"
    links = _relations(concept_graph, "BusinessAreaCoreEntity")
    assert set(links) == {"boundary", "owner"}
    _assert_link(concept_graph, links["boundary"], "BoundaryCoreEntity")
    _assert_link(concept_graph, links["owner"], "UserCoreEntity", optional=True)
    assert "same organization" in links["owner"]["properties"]["description"].lower()


def test_membership_stage_is_local_to_its_function(concept_graph: dict[str, Any]) -> None:
    stage_id = _entity(concept_graph, "StoryMapStageCoreEntity")["id"]
    labels = {node["id"]: node["label"] for node in concept_graph["nodes"]}
    domains = [
        labels[edge["target_id"]]
        for edge in concept_graph["edges"]
        if edge["type"] == "domain" and edge["source_id"] == stage_id
    ]
    assert domains == ["StoryMapDomain"]
    maps = _relations(concept_graph, "StoryMapCoreEntity")
    _assert_link(concept_graph, maps["boundary"], "BoundaryCoreEntity")
    assert "one map per boundary" in _entity(concept_graph, "StoryMapCoreEntity")["properties"]["description"].lower()
    fields = _fields(concept_graph, "StoryMapStageCoreEntity")
    assert fields["name"]["field_type"] == "str"
    assert fields["position"]["field_type"] == "int"
    for key in ("name", "position"):
        assert "function" in fields[key]["description"].lower()
    stage = _relations(concept_graph, "StoryMapStageCoreEntity")
    assert set(stage) == {"business_area", "owner", "user_stories"}
    _assert_link(concept_graph, stage["business_area"], "BusinessAreaCoreEntity")
    _assert_link(concept_graph, stage["owner"], "UserCoreEntity", optional=True)
    _assert_link(concept_graph, stage["user_stories"], "UserStoryCoreEntity", many=True, inverse="stage")
    stories = _relations(concept_graph, "UserStoryCoreEntity")
    _assert_link(concept_graph, stories["stage"], "StoryMapStageCoreEntity", inverse="user_stories")
    steps = _relations(concept_graph, "PlanStepCoreEntity")
    _assert_link(concept_graph, steps["container"], "ContainerCoreEntity")
    assert "same boundary" in steps["container"]["properties"]["description"].lower()


def test_membership_boundary_is_independent_of_business_plugins(concept_graph: dict[str, Any]) -> None:
    links = _relations(concept_graph, "BoundaryCoreEntity")
    assert set(links) == {"organization", "granted_users", "owner"}


def test_membership_identity_stays_with_the_platform(concept_graph: dict[str, Any]) -> None:
    common = {"id": "str", "name": "str", "created_at": "datetime", "updated_at": "datetime | None"}
    expected = {
        "OrganizationCoreEntity": {**common, "code": "str"},
        "UserCoreEntity": {**common, "job_title": "str | None", "is_admin": "bool", "status": "UserLifecycle"},
        "BoundaryCoreEntity": {**common, "description": "str", "is_open": "bool"},
    }
    for owner, types in expected.items():
        fields = _fields(concept_graph, owner)
        assert {field: props["field_type"] for field, props in fields.items()} == types
    organization = _entity(concept_graph, "OrganizationCoreEntity")["properties"]["description"].lower()
    assert "active administrator" in organization
    user = _entity(concept_graph, "UserCoreEntity")["properties"]["description"].lower()
    assert "one or more sign-ins" in user and "at most one user per organization" in user


def test_membership_organization_owns_its_users_and_boundaries(concept_graph: dict[str, Any]) -> None:
    organization = _relations(concept_graph, "OrganizationCoreEntity")
    assert set(organization) == {"users", "boundaries"}
    for collection, member in (("users", "UserCoreEntity"), ("boundaries", "BoundaryCoreEntity")):
        _assert_link(
            concept_graph, organization[collection], member, many=True, composition=True, inverse="organization"
        )
        reverse = _relations(concept_graph, member)["organization"]
        _assert_link(concept_graph, reverse, "OrganizationCoreEntity", inverse=collection)


def test_membership_proposed_access_is_separate_from_existing_associations(concept_graph: dict[str, Any]) -> None:
    description = _entity(concept_graph, "BoundaryCoreEntity")["properties"]["description"]
    assert "associated users" in description.lower() and "grant" in description.lower()
    fields = _fields(concept_graph, "BoundaryCoreEntity")
    boundary = _relations(concept_graph, "BoundaryCoreEntity")
    user = _relations(concept_graph, "UserCoreEntity")
    assert set(user) == {"organization", "owned_boundaries", "granted_boundaries"}
    _assert_link(concept_graph, boundary["owner"], "UserCoreEntity", optional=True, inverse="owned_boundaries")
    _assert_link(concept_graph, user["owned_boundaries"], "BoundaryCoreEntity", many=True, inverse="owner")
    _assert_link(concept_graph, boundary["granted_users"], "UserCoreEntity", many=True, inverse="granted_boundaries")
    _assert_link(concept_graph, user["granted_boundaries"], "BoundaryCoreEntity", many=True, inverse="granted_users")
    for props in (
        fields["description"],
        fields["is_open"],
        boundary["owner"]["properties"],
        boundary["granted_users"]["properties"],
        user["owned_boundaries"]["properties"],
        user["granted_boundaries"]["properties"],
    ):
        assert props["description"].startswith("Proposed in #16")


def test_membership_user_lifecycle_is_organization_local(concept_graph: dict[str, Any]) -> None:
    user = _entity(concept_graph, "UserCoreEntity")["id"]
    nodes = {node["id"]: node for node in concept_graph["nodes"]}
    edges = concept_graph["edges"]
    (link,) = [edge for edge in edges if edge["type"] == "lifecycle" and edge["source_id"] == user]
    assert link["properties"]["field_name"] == "status"
    lifecycle = nodes[link["target_id"]]
    description = lifecycle["properties"]["description"].lower()
    assert "this organization" in description and "no removal action" in description
    states = {
        edge["target_id"]: edge["properties"]["state_key"]
        for edge in edges
        if edge["type"] == "lifecycle_contains_state" and edge["source_id"] == lifecycle["id"]
    }
    assert {key: nodes[node_id]["type"] for node_id, key in states.items()} == {
        "active": "StateInitial",
        "blocked": "StateIntermediate",
        "removed": "StateFinal",
    }
    transitions = {
        (states[edge["source_id"]], states[edge["target_id"]])
        for edge in edges
        if edge["type"] == "lifecycle_transition" and edge["source_id"] in states
    }
    assert transitions == {("active", "blocked"), ("blocked", "active"), ("blocked", "removed")}


def test_landscape_groups_systems_by_explicit_functions(concept_graph: dict[str, Any]) -> None:
    system = _relations(concept_graph, "SoftwareSystemCoreEntity")
    assert set(system) == {"boundary", "responsible_function", "served_functions", "containers"}
    _assert_link(concept_graph, system["boundary"], "BoundaryCoreEntity")
    _assert_link(concept_graph, system["responsible_function"], "BusinessAreaCoreEntity")
    _assert_link(concept_graph, system["served_functions"], "BusinessAreaCoreEntity", many=True)
    assert set(_relations(concept_graph, "BusinessAreaCoreEntity")) == {"boundary", "owner"}
    assert set(_relations(concept_graph, "BoundaryCoreEntity")) == {"organization", "owner", "granted_users"}


def test_landscape_variants_share_the_system_identity(concept_graph: dict[str, Any]) -> None:
    head = _entity(concept_graph, "SoftwareSystemCoreEntity")
    fields = _fields(concept_graph, head["label"])
    assert fields["id"]["primary_key_hint"]
    assert fields["created_at"]["field_type"] == "datetime"
    assert fields["updated_at"]["field_type"] == "datetime | None"
    assert fields["name"]["field_type"] == fields["description"]["field_type"] == "str"
    variants = {"digital_product": "DigitalProductSpecEntity", "external_system": "ExternalSystemSpecEntity"}
    dictionary = _entity(concept_graph, "SoftwareSystemKindEnumEntity")
    assert sorted(item["code"] for item in dictionary["properties"]["values"]) == sorted(variants)
    choices = [
        e for e in concept_graph["edges"] if e["type"] == "entity_specialization" and e["source_id"] == head["id"]
    ]
    assert sorted(e["properties"]["classifier_value"] for e in choices) == sorted(variants)
    for choice in choices:
        props = choice["properties"]
        kind = props["classifier_value"]
        variant = _entity(concept_graph, variants[kind])
        assert props["dictionary_qualname"] == dictionary["id"]
        assert props["field_name"] == "kind" and props["relation_type"] == "specialization"
        assert props["cardinality"] == "one" and props["has_inverse"] is True
        assert choice["target_id"] == variant["id"]
        (parent,) = [
            e for e in concept_graph["edges"] if e["type"] == "parent_entity" and e["source_id"] == variant["id"]
        ]
        assert parent["target_id"] == parent["properties"]["head_entity_id"] == head["id"]
        assert parent["properties"]["classifier_value"] == kind
        assert parent["properties"]["field_name"] == "software_system"
        assert parent["properties"]["inverse_field"] == "kind"
        own = _fields(concept_graph, variant["label"])
        assert set(own) == {"id", "software_system"}
        assert own["id"]["primary_key_hint"] and own["id"]["field_type"] == fields["id"]["field_type"]
        assert own["software_system"]["field_type"] == head["label"]


def test_landscape_only_one_system_owns_each_container(concept_graph: dict[str, Any]) -> None:
    product = _relations(concept_graph, "DigitalProductSpecEntity")
    assert set(product) == {"owner"}
    _assert_link(concept_graph, product["owner"], "UserCoreEntity", optional=True)
    assert not _relations(concept_graph, "ExternalSystemSpecEntity")
    system = _relations(concept_graph, "SoftwareSystemCoreEntity")
    _assert_link(
        concept_graph,
        system["containers"],
        "ContainerCoreEntity",
        many=True,
        composition=True,
        inverse="software_system",
    )
    container = _relations(concept_graph, "ContainerCoreEntity")
    assert set(container) == {"boundary", "software_system", "owner", "published_interfaces", "used_interfaces"}
    _assert_link(concept_graph, container["software_system"], "SoftwareSystemCoreEntity", inverse="containers")
    _assert_link(concept_graph, container["boundary"], "BoundaryCoreEntity")
    _assert_link(concept_graph, container["owner"], "UserCoreEntity", optional=True)


def test_landscape_consumers_use_a_published_interface(concept_graph: dict[str, Any]) -> None:
    fields = _fields(concept_graph, "InterfaceCoreEntity")
    for field in ("name", "description", "protocol"):
        assert fields[field]["field_type"] == "str"
    container = _relations(concept_graph, "ContainerCoreEntity")
    interface = _relations(concept_graph, "InterfaceCoreEntity")
    assert set(interface) == {"publisher", "consumers"}
    _assert_link(
        concept_graph,
        container["published_interfaces"],
        "InterfaceCoreEntity",
        many=True,
        composition=True,
        inverse="publisher",
    )
    _assert_link(concept_graph, interface["publisher"], "ContainerCoreEntity", inverse="published_interfaces")
    _assert_link(concept_graph, container["used_interfaces"], "InterfaceCoreEntity", many=True, inverse="consumers")
    _assert_link(concept_graph, interface["consumers"], "ContainerCoreEntity", many=True, inverse="used_interfaces")


def test_landscape_container_sources_are_independent_and_optional(concept_graph: dict[str, Any]) -> None:
    fields = _fields(concept_graph, "ContainerCoreEntity")
    sources = {"repository_url", "repository_branch", "repository_graph_path", "graph_url", "service_url"}
    assert set(fields) == sources | {"id", "name", "kind", "description", "created_at", "updated_at"}
    for key in ("name", "kind", "description"):
        assert fields[key]["field_type"] == "str"
    for key in sources:
        assert fields[key]["field_type"] == "str | None"
    assert "relative" in fields["repository_graph_path"]["description"].lower()
    assert "live" in fields["graph_url"]["description"].lower()
    assert "running service" in fields["service_url"]["description"].lower()


# Expectations are independent of both the model's decorators and the saved graph.
OWNERSHIP = {
    "Organization": {"OrganizationCoreEntity", "UserCoreEntity", "BoundaryCoreEntity"},
    "Backbone": {"BusinessAreaCoreEntity"},
    "Landscape": {
        "SoftwareSystemCoreEntity",
        "SoftwareSystemKindEnumEntity",
        "DigitalProductSpecEntity",
        "ExternalSystemSpecEntity",
        "ContainerCoreEntity",
        "InterfaceCoreEntity",
    },
    "StoryMap": {
        "StoryMapCoreEntity",
        "StoryMapStageCoreEntity",
        "ReleaseSliceCoreEntity",
        "InitiativeKindEnumEntity",
        "InitiativeCoreEntity",
        "UserStoryCoreEntity",
        "PlanStepCoreEntity",
    },
}


def test_projection_export_matches_protocol_and_saved_bytes(concept_graph: dict[str, Any]) -> None:
    schema_path = ROOT / "packages/open-gnomon-protocol/graph/2.0.json"
    assert concept_graph["schema_version"] == "2.0"
    assert graph_schema("2.0") == json.loads(schema_path.read_bytes())
    check_graph(concept_graph)
    again = json.loads(subprocess.check_output([sys.executable, MODEL / "build_graph.py"], cwd=ROOT))
    assert render(concept_graph) == render(again) == (MODEL / "graph.json").read_bytes()


def test_projection_identifiers_and_descriptions(concept_graph: dict[str, Any]) -> None:
    nodes = {node["id"]: node for node in concept_graph["nodes"]}
    edges = concept_graph["edges"]
    assert len(nodes) == len(concept_graph["nodes"])
    assert len({edge["id"] for edge in edges}) == len(edges)
    for node in nodes.values():
        if node["type"] in {"Entity", "Domain", "Resource", "Lifecycle"}:
            assert node["properties"]["description"].strip(), node["id"]
    for edge in edges:
        source, target = nodes[edge["source_id"]], nodes[edge["target_id"]]
        props = edge["properties"]
        if edge["type"] in {"entity_relation", "entity_specialization"}:
            assert props["description"].strip(), edge["id"]
        if edge["type"] == "entity_field":
            # AOA synthesizes an id row on closed dictionaries. Their declared identity is code.
            if source["properties"]["entity_kind"] == "enum" and props["field_name"] == "id":
                assert target["properties"]["primary_key_hint"]
            else:
                assert target["properties"]["description"].strip(), target["id"]


def test_projection_ownership_matches_both_axes(concept_graph: dict[str, Any]) -> None:
    labels = {n["id"]: n["label"] for n in concept_graph["nodes"]}
    for kind, suffix in (("Domain", "Domain"), ("Resource", "Storage"), ("Entity", "")):
        actual = [n["label"] for n in concept_graph["nodes"] if n["type"] == kind]
        expected = [group + suffix for group in OWNERSHIP] if suffix else set().union(*OWNERSHIP.values())
        assert sorted(actual) == sorted(expected)
    for kind, suffix in (("domain", "Domain"), ("resource_entity", "Storage")):
        actual_pairs = []
        for edge in concept_graph["edges"]:
            if edge["type"] == kind:
                pair = labels[edge["source_id"]], labels[edge["target_id"]]
                actual_pairs.append(pair if kind == "domain" else pair[::-1])
        assert sorted(actual_pairs) == sorted(
            (entity, group + suffix) for group, entities in OWNERSHIP.items() for entity in entities
        )


def test_projection_dictionary_covers_the_specializations(concept_graph: dict[str, Any]) -> None:
    dictionary = _entity(concept_graph, "SoftwareSystemKindEnumEntity")
    codes = {entry["code"] for entry in dictionary["properties"]["values"]}
    nodes = {node["id"]: node for node in concept_graph["nodes"]}
    choices = [e for e in concept_graph["edges"] if e["type"] == "entity_specialization"]
    assert sorted(e["properties"]["classifier_value"] for e in choices) == sorted(codes)
    assert all(e["properties"]["dictionary_qualname"] == dictionary["id"] for e in choices)
    assert {e["target_id"] for e in choices} == {
        key for key, node in nodes.items() if node["properties"].get("entity_kind") == "spec"
    }


def test_projection_preserves_status_transitions(concept_graph: dict[str, Any]) -> None:
    expected = {
        "UserCoreEntity": {"active": {"blocked"}, "blocked": {"active", "removed"}},
        "InitiativeCoreEntity": {"draft": {"approved", "rejected"}, "approved": {"done", "rejected"}},
        "UserStoryCoreEntity": {
            "backlog": {"elaboration", "rejected"},
            "elaboration": {"backlog", "ready", "rejected"},
            "ready": {"elaboration", "in_progress", "rejected"},
            "in_progress": {"elaboration", "done", "rejected"},
        },
        "PlanStepCoreEntity": {"todo": {"done"}},
    }
    nodes = {node["id"]: node for node in concept_graph["nodes"]}
    edges = concept_graph["edges"]
    links = [edge for edge in edges if edge["type"] == "lifecycle"]
    assert sorted(nodes[e["source_id"]]["label"] for e in links) == sorted(expected)
    for link in links:
        owner = nodes[link["source_id"]]["label"]
        assert link["properties"]["field_name"] == "status"
        lifecycle = link["target_id"]
        states = {
            e["target_id"]: e["properties"]["state_key"]
            for e in edges
            if e["type"] == "lifecycle_contains_state" and e["source_id"] == lifecycle
        }
        pairs = [(start, end) for start, targets in expected[owner].items() for end in targets]
        assert set(states.values()) == {state for pair in pairs for state in pair}
        # The export records each transition on both its state and its lifecycle.
        for sources in (states.keys(), {lifecycle}):
            actual = []
            for e in edges:
                if e["type"] != "lifecycle_transition" or e["source_id"] not in sources:
                    continue
                props = e["properties"]
                if e["source_id"] != lifecycle:
                    assert states[e["source_id"]] == props["from_state"]
                assert states[e["target_id"]] == props["to_state"]
                actual.append((props["from_state"], props["to_state"]))
            assert sorted(actual) == sorted(pairs), owner


async def _list_entities(graph: dict[str, Any], groups: list[str], *, neighbors: bool) -> ListEntitiesAction.Result:
    ids = {n["label"]: n["id"] for n in graph["nodes"] if n["type"] == "Domain"}
    params = ListEntitiesAction.Params(
        domain_qualnames=[ids[group + "Domain"] for group in groups], include_one_hop_neighbors=neighbors
    )
    storage = DuckDBGraphStorage.build_from_json(graph)
    try:
        connections = {DUCKDB_GRAPH_CONNECTION_KEY: storage}
        return await ListEntitiesAction().build_domain_payload_summary(params, BaseState(), None, connections)
    finally:
        storage.connection.close()


def _assert_business_roles(graph: dict[str, Any], answer: ListEntitiesAction.Result) -> None:
    system = _entity(graph, "SoftwareSystemCoreEntity")["id"]
    function = _entity(graph, "BusinessAreaCoreEntity")["id"]
    roles = [r for r in answer.relations if r["source"] == system and r["target"] == function]
    assert sorted((r["source_field"], r["target_cardinality"]) for r in roles) == [
        ("responsible_function", "one"),
        ("served_functions", "zero_many"),
    ]
    assert all(r["target_field"] is None and r["relationship_kind"] == "association" for r in roles)


async def test_projection_erd_shows_all_groups_and_request_wide_links(concept_graph: dict[str, Any]) -> None:
    answer = await _list_entities(concept_graph, list(OWNERSHIP), neighbors=False)
    assert answer.storage_known is True
    nodes = {n["id"]: n["label"] for n in concept_graph["nodes"]}
    resources = {n["label"]: n["id"] for n in concept_graph["nodes"] if n["type"] == "Resource"}
    assert sorted(r["id"] for r in answer.resources) == sorted(resources.values())
    assert len(answer.resources) == len(answer.domain_slices) == 4
    slices = {nodes[s["domain_qualname"]]: s["list_entities"] for s in answer.domain_slices}
    for owner, expected in OWNERSHIP.items():
        rows = slices[owner + "Domain"]["entities"]
        assert sorted(nodes[row["id"]] for row in rows) == sorted(expected)
        for row in rows:
            assert row["resource_ids"] == [resources[owner + "Storage"]]
    _assert_business_roles(concept_graph, answer)


async def test_projection_erd_landscape_includes_both_roles_in_one_hop(concept_graph: dict[str, Any]) -> None:
    answer = await _list_entities(concept_graph, ["Landscape"], neighbors=True)
    (landscape,) = answer.domain_slices
    assert _entity(concept_graph, "BusinessAreaCoreEntity")["id"] in {
        row["id"] for row in landscape["list_entities"]["entities"]
    }
    _assert_business_roles(concept_graph, answer)
