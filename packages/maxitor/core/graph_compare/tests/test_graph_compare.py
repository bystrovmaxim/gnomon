# packages/maxitor/core/graph_compare/tests/test_graph_compare.py
"""``compare``: one status per element, every difference by its path, the counts, and the refusals."""

from __future__ import annotations

from typing import Any

import pytest
from maxitor.graph_compare import Change, Counts, Difference, GraphNotComparableError, Status, changed_inside, compare


def _graph(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], version: str = "1.1") -> dict[str, Any]:
    """A minimal document: a version, nodes and edges."""
    return {"schema_version": version, "nodes": nodes, "edges": edges}


def _node(node_id: str, label: str = "", **properties: Any) -> dict[str, Any]:
    """A node of type ``Entity`` with the given properties."""
    return {"id": node_id, "type": "Entity", "label": label or node_id, "properties": properties}


def _edge(source: str, edge_type: str, target: str, **properties: Any) -> dict[str, Any]:
    """A ``1.0`` edge row: no ``id``."""
    return {"source_id": source, "target_id": target, "type": edge_type, "relationship": "Association", "is_dag": False, "properties": properties}


def _with_id(edge: dict[str, Any], edge_id: str) -> dict[str, Any]:
    """The same edge as ``1.1`` writes it."""
    return {"id": edge_id, **edge}


OFFER, CORE, DETAIL = _node("a.Offer"), _node("a.Core"), _node("a.Detail")
CHOSEN = _with_id(_edge("a.Offer", "entity_relation", "a.Core", field_name="chosen"), "a.Offer|entity_relation|chosen")


def test_every_status_and_the_counts() -> None:
    """An added, a removed, a changed and an unchanged node, each once; the counts follow."""
    older = _graph([_node("a.Kept"), _node("a.Gone"), _node("a.Moved", "Old")], [])
    newer = _graph([_node("a.Kept"), _node("a.Moved", "New"), _node("a.Come")], [])
    result = compare(older, newer)
    assert {node_id: item.status for node_id, item in result.nodes.items()} == {
        "a.Kept": Status.UNCHANGED,
        "a.Gone": Status.REMOVED,
        "a.Moved": Status.CHANGED,
        "a.Come": Status.ADDED,
    }
    assert list(result.nodes) == ["a.Kept", "a.Gone", "a.Moved", "a.Come"]
    assert result.node_counts == Counts(added=1, removed=1, changed=1)
    assert result.edge_counts == Counts()
    assert result.nodes["a.Moved"].differences == (Difference(("label",), Change.CHANGED, "Old", "New"),)
    assert result.nodes["a.Kept"].differences == ()


def test_two_edges_between_the_same_nodes_each_get_their_own_status() -> None:
    """Edges are told apart by id, not by the pair of nodes they join."""
    uses = _with_id(_edge("a.Offer", "uses", "a.Core"), "a.Offer|uses|a.Core")
    owns = _with_id(_edge("a.Offer", "owns", "a.Core"), "a.Offer|owns|a.Core")
    owns_changed = {**owns, "is_dag": True}
    result = compare(_graph([OFFER, CORE], [uses, owns]), _graph([OFFER, CORE], [uses, owns_changed]))
    assert result.edges["a.Offer|uses|a.Core"].status is Status.UNCHANGED
    assert result.edges["a.Offer|owns|a.Core"].status is Status.CHANGED


def test_a_relation_pointing_elsewhere_is_one_changed_edge() -> None:
    """A retargeted relation keeps its id, so it is changed — not removed and added — and names both targets."""
    retargeted = {**CHOSEN, "target_id": "a.Detail"}
    result = compare(_graph([OFFER, CORE, DETAIL], [CHOSEN]), _graph([OFFER, CORE, DETAIL], [retargeted]))
    assert list(result.edges) == ["a.Offer|entity_relation|chosen"]
    assert result.edges["a.Offer|entity_relation|chosen"].differences == (
        Difference(("target_id",), Change.CHANGED, "a.Core", "a.Detail"),
    )
    assert result.edge_counts == Counts(changed=1)


def test_a_nested_difference_is_named_by_its_full_path() -> None:
    """A leaf deep in a property is named from the element's top; a nested key that came or went too."""
    schema_a = {"properties": {"erid": {"type": "string"}, "old": {"type": "integer"}}}
    schema_b = {"properties": {"erid": {"type": ["string", "null"]}, "new": {"type": "boolean"}}}
    result = compare(_graph([_node("a.X", json_schema=schema_a)], []), _graph([_node("a.X", json_schema=schema_b)], []))
    assert result.nodes["a.X"].differences == (
        Difference(("properties", "json_schema", "properties", "erid", "type"), Change.CHANGED, "string", ["string", "null"]),
        Difference(("properties", "json_schema", "properties", "new"), Change.ADDED, None, {"type": "boolean"}),
        Difference(("properties", "json_schema", "properties", "old"), Change.REMOVED, {"type": "integer"}, None),
    )


def test_a_list_is_one_value() -> None:
    """A list changed as a whole; its path ends at the property, never at an item."""
    result = compare(_graph([_node("a.X", tags=["a", "b"])], []), _graph([_node("a.X", tags=["b", "a"])], []))
    assert result.nodes["a.X"].differences == (Difference(("properties", "tags"), Change.CHANGED, ["a", "b"], ["b", "a"]),)


def test_a_rename_is_a_removal_and_an_addition() -> None:
    """Identity is the id: a node under a new id is another node."""
    result = compare(_graph([_node("a.Old", "Same")], []), _graph([_node("a.New", "Same")], []))
    assert result.nodes["a.Old"].status is Status.REMOVED
    assert result.nodes["a.New"].status is Status.ADDED


def test_two_equal_graphs_are_all_unchanged() -> None:
    """Nothing changed: every element unchanged, every count zero — whatever the order in the arrays."""
    older = _graph([OFFER, CORE, DETAIL], [CHOSEN])
    newer = _graph([DETAIL, CORE, OFFER], [CHOSEN])
    result = compare(older, newer)
    assert {item.status for item in [*result.nodes.values(), *result.edges.values()]} == {Status.UNCHANGED}
    assert result.node_counts == result.edge_counts == Counts()


def test_events_are_added_and_removed_like_any_element() -> None:
    aspect, event = _node("a.Place:finish"), _node("a.PlacedEvent")
    emits = _with_id(_edge("a.Place:finish", "@emits", "a.PlacedEvent"), "a.Place:finish|@emits|a.PlacedEvent")
    older = _graph([aspect], [], "1.2")
    newer = _graph([aspect, event], [emits], "1.3")

    added = compare(older, newer)
    removed = compare(newer, older)

    assert {key: item.status for key, item in added.nodes.items()} == {"a.Place:finish": Status.UNCHANGED, "a.PlacedEvent": Status.ADDED}
    assert {key: item.status for key, item in added.edges.items()} == {emits["id"]: Status.ADDED}
    assert (added.node_counts, added.edge_counts) == (Counts(added=1), Counts(added=1))
    assert {key: item.status for key, item in removed.edges.items()} == {emits["id"]: Status.REMOVED}
    assert (removed.node_counts, removed.edge_counts) == (Counts(removed=1), Counts(removed=1))


def test_a_1_0_graph_compares_with_a_1_1_graph() -> None:
    """A 1.0 graph's edges get the ids 1.1 writes, special rules included, so the same model is unchanged."""
    transition = _edge("a.Life", "lifecycle_transition", "a.Done", from_state="open")
    plain = _edge("a.Offer", "uses", "a.Core")
    relation = _edge("a.Offer", "entity_relation", "a.Core", field_name="chosen")
    older = _graph([OFFER, CORE], [transition, plain, relation], "1.0")
    newer = _graph(
        [OFFER, CORE],
        [
            _with_id(transition, "a.Life|lifecycle_transition|a.Done|open"),
            _with_id(plain, "a.Offer|uses|a.Core"),
            _with_id(relation, "a.Offer|entity_relation|chosen"),
        ],
    )
    result = compare(older, newer)
    assert set(result.edges) == {"a.Life|lifecycle_transition|a.Done|open", "a.Offer|uses|a.Core", "a.Offer|entity_relation|chosen"}
    assert {item.status for item in result.edges.values()} == {Status.UNCHANGED}


@pytest.mark.parametrize(
    ("document", "words"),
    [
        ({"schema_version": "9.9", "nodes": [], "edges": []}, "schema_version '9.9'"),
        ({"schema_version": "1.1", "edges": []}, "no 'nodes' list"),
        ({"schema_version": "1.1", "nodes": [], "edges": {}}, "no 'edges' list"),
        ({"schema_version": "1.1", "nodes": ["a.X"], "edges": []}, "nodes[0] is not an object"),
        ({"schema_version": "1.1", "nodes": [{"label": "X"}], "edges": []}, "nodes[0] has no string 'id'"),
        ({"schema_version": "1.1", "nodes": [], "edges": [_edge("a", "uses", "b")]}, "edges[0] has no string 'id'"),
        ({"schema_version": "1.1", "nodes": [_node("a.X"), _node("a.X")], "edges": []}, "two nodes have the id 'a.X'"),
        (_graph([], [_edge("a", "uses", "b"), _edge("a", "uses", "b")], "1.0"), "two edges have the id 'a|uses|b'"),
        (_graph([], [_edge("a", "entity_relation", "b")], "1.0"), "'entity_relation': 'field_name'"),
        (_graph([], [_edge("a|x", "uses", "b")], "1.0"), "'source_id' contains '|'"),
    ],
)
def test_what_cannot_be_compared_is_refused(document: dict[str, Any], words: str) -> None:
    """Each refusal names its cause, and which side it came from."""
    with pytest.raises(GraphNotComparableError, match=r"Graph B|Edge of type") as refused:
        compare(_graph([], []), document)
    assert words in str(refused.value)


def test_the_older_side_is_named_when_it_is_the_one_refused() -> None:
    """A refusal of A says A."""
    with pytest.raises(GraphNotComparableError, match=r"^Graph A has schema_version None"):
        compare({"nodes": [], "edges": []}, _graph([], []))


def test_two_1_6_graphs_compare_and_a_new_resource_edge_is_added() -> None:
    """A 1.6 graph is read like any known version: an ``entity_resource`` edge that appears is added."""
    store = {"id": "a.Store", "type": "Resource", "label": "a.Store", "properties": {}}
    stored = {"id": "a.Core|entity_resource|a.Store", "source_id": "a.Core", "target_id": "a.Store", "type": "entity_resource", "relationship": "Aggregation", "is_dag": True, "properties": {}}
    result = compare(_graph([CORE, store], [], "1.6"), _graph([CORE, store], [stored], "1.6"))
    assert result.edges["a.Core|entity_resource|a.Store"].status is Status.ADDED
    assert result.edge_counts == Counts(added=1)


def test_two_1_7_graphs_compare_and_a_new_data_source_edge_is_added() -> None:
    """A 1.7 graph is read like any known version: a ``resource_data_source`` edge that appears is added."""
    store = {"id": "a.Store", "type": "Resource", "label": "a.Store", "properties": {}}
    shared = {"id": "a.ShopDataSource", "type": "DataSource", "label": "a.ShopDataSource", "properties": {"description": "Shop database"}}
    on_it = {"id": "a.Store|resource_data_source|a.ShopDataSource", "source_id": "a.Store", "target_id": "a.ShopDataSource", "type": "resource_data_source", "relationship": "Aggregation", "is_dag": True, "properties": {}}
    result = compare(_graph([store, shared], [], "1.7"), _graph([store, shared], [on_it], "1.7"))
    assert result.edges["a.Store|resource_data_source|a.ShopDataSource"].status is Status.ADDED
    assert result.edge_counts == Counts(added=1)


def test_a_data_source_appearing_and_a_resource_moving_to_it_are_reported() -> None:
    """History of 1.7 graphs: a data source that appears is added; a resource moving from one data source to another removes one edge and adds another."""
    store = {"id": "a.Store", "type": "Resource", "label": "a.Store", "properties": {}}
    shop = {"id": "a.ShopDataSource", "type": "DataSource", "label": "a.ShopDataSource", "properties": {"description": "Shop database"}}
    archive = {"id": "a.ArchiveDataSource", "type": "DataSource", "label": "a.ArchiveDataSource", "properties": {"description": "Archive database"}}

    def on(source: str) -> dict[str, Any]:
        return {"id": f"a.Store|resource_data_source|{source}", "source_id": "a.Store", "target_id": source, "type": "resource_data_source", "relationship": "Aggregation", "is_dag": True, "properties": {}}

    older = _graph([store, shop], [on("a.ShopDataSource")], "1.7")
    newer = _graph([store, shop, archive], [on("a.ArchiveDataSource")], "1.7")
    result = compare(older, newer)
    assert result.nodes["a.ArchiveDataSource"].status is Status.ADDED
    assert result.edges["a.Store|resource_data_source|a.ShopDataSource"].status is Status.REMOVED
    assert result.edges["a.Store|resource_data_source|a.ArchiveDataSource"].status is Status.ADDED


def test_two_1_8_graphs_compare_and_a_relation_across_data_sources_is_added() -> None:
    """A 1.8 graph is read like any known version: a relation that appears between entities of two data sources is added."""
    order, invoice = _node("a.Order"), _node("a.Invoice")
    across = {"id": "a.Invoice|entity_relation|a.Order", "source_id": "a.Invoice", "target_id": "a.Order", "type": "entity_relation", "relationship": "Association", "is_dag": False, "properties": {}}
    result = compare(_graph([order, invoice], [], "1.8"), _graph([order, invoice], [across], "1.8"))
    assert result.edges["a.Invoice|entity_relation|a.Order"].status is Status.ADDED
    assert result.edge_counts == Counts(added=1)


def test_two_2_0_graphs_compare_and_an_entity_kept_by_a_second_resource_is_added() -> None:
    """A 2.0 graph is read like any known version: a resource that starts keeping an entity adds one ``resource_entity`` edge."""
    order = _node("a.Order")
    shop, archive = ({"id": rid, "type": "Resource", "label": rid, "properties": {"description": rid}} for rid in ("a.ShopStorage", "a.ArchiveStorage"))

    def keeps(resource: str) -> dict[str, Any]:
        return {"id": f"{resource}|resource_entity|a.Order", "source_id": resource, "target_id": "a.Order", "type": "resource_entity", "relationship": "Aggregation", "is_dag": True, "properties": {}}

    older = _graph([order, shop, archive], [keeps("a.ShopStorage")], "2.0")
    newer = _graph([order, shop, archive], [keeps("a.ShopStorage"), keeps("a.ArchiveStorage")], "2.0")
    result = compare(older, newer)
    assert result.edges["a.ArchiveStorage|resource_entity|a.Order"].status is Status.ADDED
    assert result.edge_counts == Counts(added=1)


def test_event_contract_and_subscription_history() -> None:
    event = {**_node("notes.Added", payload={"properties": {"title": {"type": "string"}}}), "type": "Event"}
    action = {**_node("Receive"), "type": "Action"}
    ref = {**_node("event:org.notes:Added", writer="org.notes", event="Added"), "type": "EventReference"}
    link = _with_id(_edge("Receive", "subscribes", ref["id"], selectors=[{"levels": "any"}]), "Receive|subscribes|event:org.notes:Added")
    old = _graph([event, action, ref], [link], "2.1")
    assert compare(old, old).node_counts == Counts()
    assert compare(old, old).edge_counts == Counts()
    newer = _graph([
        {**event, "properties": {"payload": {"properties": {"title": {"type": "integer"}}}}},
        action, {**ref, "label": "Added by Notes"},
    ], [{**link, "properties": {"selectors": [{"levels": ["info"]}]}}], "2.1")
    diff = compare(old, newer)
    assert diff.nodes["notes.Added"].differences[0].path == ("properties", "payload", "properties", "title", "type")
    parts = changed_inside(old, newer, diff, root_type="Action", drawn_types={"Action"}, through=set())
    assert {part.type for part in parts["Receive"]} == {"subscribes", "EventReference"}
    historical = _graph([action], [], "2.0")
    assert compare(historical, old).edges[link["id"]].status is Status.ADDED
    assert compare(old, historical).nodes[ref["id"]].status is Status.REMOVED


def test_hidden_typed_event_changes_are_visible_from_the_emitter() -> None:
    domain = {**_node("notes"), "type": "Domain"}
    event = {**_node("Added", qualified_name="org.notes:Added", pairs=[]), "type": "Event"}
    link = _with_id(_edge("notes", "domain_event", "Added"), "notes|domain_event|Added")
    old = _graph([domain, event], [link], "2.1")
    current = {**event, "properties": {**event["properties"], "pairs": [{"channel": "business", "level": "info"}]}}
    new = _graph([domain, current], [link], "2.1")
    parts = changed_inside(old, new, compare(old, new), root_type="Domain", drawn_types={"Domain"}, through=set())
    assert [part.id for part in parts["notes"]] == ["Added"]
