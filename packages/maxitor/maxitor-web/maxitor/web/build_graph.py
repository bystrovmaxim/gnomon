# packages/maxitor/maxitor-web/maxitor/web/build_graph.py
"""
Build Maxitor's graph — the front and the core — and write it to standard output: the build command of the ``maxitor``
entry in ``graph-builder.toml``.

═══════════════════════════════════════════════════════════════════════════════
PURPOSE
═══════════════════════════════════════════════════════════════════════════════

Maxitor is itself an AOA service. ``graph-builder write`` runs
``python -m maxitor.web.build_graph`` and saves what it prints in
``packages/maxitor/maxitor-web/graph.json``, so every change to the front or the core carries its graph.
The core (``maxitor.core``) is in the same graph, so the file's history goes on unbroken from before the core
existed; ``repo-graph-port`` keeps its own file beside it.

═══════════════════════════════════════════════════════════════════════════════
ARCHITECTURE / DATA FLOW
═══════════════════════════════════════════════════════════════════════════════

Walk both service packages in module-name order, including internal actions with no routes.
A fresh process keeps the installed extensions and test hosts out of the service graph.
"""

from __future__ import annotations

import importlib
import pkgutil
import sys

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def _load_package(name: str) -> None:
    """Discover every module below one service root without using extension entry points."""
    package = importlib.import_module(name)
    modules = pkgutil.iter_modules(package.__path__, prefix=f"{name}.")
    for module in sorted(modules, key=lambda item: item.name):
        # The plugins package also holds the separate installer and runner. The server loads
        # its own part of that shared package through its registered routes.
        if module.name == "maxitor.core.plugins":
            continue
        if module.ispkg:
            _load_package(module.name)
        else:
            importlib.import_module(module.name)


def main() -> None:
    """Write Maxitor's graph document to standard output."""
    _load_package("maxitor.core")
    _load_package("maxitor.web")
    sys.stdout.write(create_node_graph_coordinator().to_json())


if __name__ == "__main__":
    main()
