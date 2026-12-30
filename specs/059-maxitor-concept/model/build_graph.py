# specs/059-maxitor-concept/model/build_graph.py
"""Export the standalone model for the maxitor-concept entry in graph-builder.toml.

Run this file as a script so Python finds the local model first. The standard
graph writer validates the resulting document and saves it beside this file.
"""

from __future__ import annotations

import importlib
import sys

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def main() -> None:
    """Write the model's graph document to standard output."""
    importlib.import_module("enterprise_model")
    sys.stdout.write(create_node_graph_coordinator().to_json())


if __name__ == "__main__":
    main()
