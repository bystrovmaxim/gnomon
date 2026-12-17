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

from maxitor.core.plugins.event_graph import write_core_graph
from maxitor_plugin_sdk.events.export import load_service


def main() -> None:
    """Run in a fresh process so only this service registers its model."""
    load_service("maxitor.core", shared=("maxitor.core.plugins",))
    load_service("maxitor.web")
    write_core_graph()


if __name__ == "__main__":
    main()
