"""Project each core process with the same writer identity and the same release's offers."""

from importlib.resources import files

import yaml
from maxitor_plugin_sdk.events.export import export_graph, write_export

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def write_core_graph() -> None:
    """Read only the passport data to avoid loading a web action into an installer or runner."""
    passport = yaml.safe_load(files("maxitor.core").joinpath("maxitor-core.yaml").read_text(encoding="utf-8"))
    write_export(export_graph(create_node_graph_coordinator(), writer="core", events=passport.get("events", {})))
