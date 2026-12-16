"""Project each core process with the same writer identity and the same release's offers."""

from importlib.metadata import version
from importlib.resources import files

from maxitor_plugin_sdk.compat import CorePassport
from maxitor_plugin_sdk.events.export import export_graph, write_export
from maxitor_plugin_sdk.extensions.files import read_yaml

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def write_core_graph() -> None:
    """Read only the passport data to avoid loading a web action into an installer or runner."""
    passport = read_yaml(files("maxitor.core").joinpath("maxitor-core.yaml").read_bytes(), "maxitor-core.yaml")
    core = CorePassport.of({**passport, "version": version("maxitor")})
    write_export(export_graph(create_node_graph_coordinator(), writer="core", capture=True, events={"sends": list(core.sends)}))
