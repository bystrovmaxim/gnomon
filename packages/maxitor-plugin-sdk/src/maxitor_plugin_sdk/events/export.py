"""Enrich a loaded AOA machine's local graph with the event evidence of this service alone."""

from __future__ import annotations

import importlib
import json
import pkgutil
import sys
from collections.abc import Mapping
from itertools import product
from typing import Any

from aoa.action_machine.adapters.base_adapter import BaseAdapter
from aoa.action_machine.graph.core.node_graph_coordinator import NodeGraphCoordinator
from aoa.action_machine.logging.channel import Channel
from aoa.action_machine.logging.level import Level
from maxitor_plugin_sdk.events.projection import canonical, project

type Document = dict[str, Any]


def load_service(package_name: str, *, shared: tuple[str, ...] = ()) -> None:
    """Import a service's modules in name order. Shared domains enter through their service's imports."""
    package = importlib.import_module(package_name)
    modules = pkgutil.iter_modules(package.__path__, prefix=f"{package_name}.")
    for module in sorted(modules, key=lambda item: item.name):
        if module.name in shared or module.name.endswith((".__main__", ".build_graph")):
            continue
        if module.ispkg:
            load_service(module.name, shared=shared)
        else:
            importlib.import_module(module.name)


def write_export(graph: Document) -> None:
    """A normal build prints the graph. Hatch requests its projection for the distribution version."""
    match sys.argv[1:]:
        case []:
            data = graph
        case ["--event-contract", version]:
            data = project(graph, version)
        case _:
            raise ValueError("expected no arguments or --event-contract VERSION")
    sys.stdout.buffer.write(canonical(data))


def _typed_events(coordinator: NodeGraphCoordinator, writer: str) -> dict[str, Document]:
    """Serialize only the event's wire fields. AOA excludes its logging metadata from serialization."""
    types: dict[str, Document] = {}
    for node in coordinator.get_nodes_by_type("Event"):
        model = node.node_obj
        name = model.__name__
        if name in types:
            raise ValueError(f"{writer}: ambiguous event {name}")
        payload = model.model_json_schema(mode="serialization")
        binding: str | None = "address"
        if writer == "core":
            fields = payload["properties"]
            binding = "organization_id" if fields.get("organization_id", {}).get("type") == "string" else None
        types[name] = {"qualified_name": f"{writer}:{name}", "organization": binding, "payload": payload, "pairs": []}
    return types


def _add_offers(types: dict[str, Document], sends: list[Document]) -> None:
    """A declaration contributes its own product. Two declarations never grant their cross product."""
    for send in sends:
        name = send["event"]
        if name not in types:
            raise ValueError(f"unknown event {name}")
        event = types[name]
        binding = event["organization"]
        if "organization_field" in send and (binding == "address" or send["organization_field"] != binding):
            raise ValueError(f"{name}: invalid organization_field")
        if binding is None or (binding != "address" and "organization_field" not in send):
            raise ValueError(f"{name}: missing organization_field")
        if not send["channels"] or not send["levels"]:
            raise ValueError(f"{name}: empty offer")
        for channel, level in product(send["channels"], send["levels"]):
            if channel not in Channel.__members__ or level not in Level.__members__:
                raise ValueError(f"{name}: unsupported pair {channel}/{level}")
            pair = {"channel": channel, "level": level}
            if pair not in event["pairs"]:
                event["pairs"].append(pair)
        event["pairs"].sort(key=canonical)


def _receiver(graph: Document, coordinator: NodeGraphCoordinator, adapter: BaseAdapter[Any] | None, prefix: str, path: str) -> str:
    """Bind a declared path to the POST registration, action, machine roles and input model."""
    if adapter is None or adapter.machine.graph_coordinator is not coordinator:
        raise ValueError(f"{path}: receiver needs its own machine's adapter")
    routes = [route for route in adapter.routes if route.path == prefix + path and route.method == "POST"]
    if len(routes) != 1:
        raise ValueError(f"{path}: expected one registered POST receiver")
    route = routes[0]
    actions = [node.node_id for node in coordinator.get_nodes_by_type("Action") if node.node_obj is route.action_class]
    if len(actions) != 1:
        raise ValueError(f"{path}: missing receiver action")
    action = actions[0]
    roles = sorted(e["target_id"] for e in graph["edges"] if e["source_id"] == action and e["type"] == "@check_roles")
    props = next(node["properties"] for node in graph["nodes"] if node["id"] == action)
    if "receiver" in props and props["receiver"]["path"] != path:
        raise ValueError(f"{path}: ambiguous receiver action {action}")
    props["receiver"] = {
        "path": path, "route": route.path, "roles": roles,
        "envelope": route.effective_request_model.model_json_schema(mode="validation"),
    }
    return action


def _subscribe(graph: Document, action: str, reference: Document, selector: Document | None) -> None:
    """Several filters on the same action and reference share one stable association."""
    journal = "scope" in reference
    label = "journal:organization" if journal else f"{reference['writer']}:{reference['event']}"
    target = label if journal else f"event:{label}"
    if not any(node["id"] == target for node in graph["nodes"]):
        graph["nodes"].append({"id": target, "type": "EventReference", "label": label, "properties": reference})
    identity = f"{action}|subscribes|{target}"
    edge = next((e for e in graph["edges"] if e["id"] == identity), None)
    if edge is None:
        edge = {
            "id": identity, "type": "subscribes", "source_id": action, "target_id": target,
            "relationship": "Association", "is_dag": False, "properties": reference if journal else {"selectors": []},
        }
        graph["edges"].append(edge)
    if selector is not None and selector not in edge["properties"]["selectors"]:
        edge["properties"]["selectors"].append(selector)
        edge["properties"]["selectors"].sort(key=canonical)


def export_graph(
    coordinator: NodeGraphCoordinator, *, writer: str, events: Mapping[str, Any],
    adapter: BaseAdapter[Any] | None = None, prefix: str = "", capture: bool = False,
) -> Document:
    """Export an isolated service. Capture capability is independent of offers and subscriptions."""
    graph: Document = json.loads(coordinator.to_json())
    graph["schema_version"] = "2.1"
    graph["event_source"] = {"writer": writer, "capture": capture}
    types = _typed_events(coordinator, writer)
    _add_offers(types, events.get("sends", []))
    for node in graph["nodes"]:
        if node["type"] == "Event":
            node["properties"] = types[node["label"]]
    if "journal" in events:
        journal = events["journal"]
        if journal["scope"] != "organization" or events.get("receives"):
            raise ValueError("the organization journal requires a separate receiver")
        action = _receiver(graph, coordinator, adapter, prefix, journal["receiver"])
        _subscribe(graph, action, {"scope": "organization"}, None)
    for request in events.get("receives", []):
        action = _receiver(graph, coordinator, adapter, prefix, request["receiver"])
        names = request["events"]
        selector = {key: "any" if request[key] == "any" else sorted(request[key]) for key in ("channels", "levels")}
        for name in (["any"] if names == "any" else names):
            _subscribe(graph, action, {"writer": request["from"], "event": name}, selector)
    for key in ("nodes", "edges"):
        graph[key].sort(key=lambda row: row["id"])
    return graph
