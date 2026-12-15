# packages/maxitor/tools/plugin-runner/maxitor/plugin_runner/build_graph.py
"""
Build the runner's own graph and write it to standard output — the build command of the ``plugin-runner`` entry in
``graph-builder.toml``.

The runner is a service (constitution rule 60): it keeps its graph beside its code, built from its own modules
including internal actions and the runner's actions of the domain plugins.
"""

from __future__ import annotations

from maxitor.core.plugins.event_graph import write_core_graph
from maxitor_plugin_sdk.events.export import load_service


def main() -> None:
    """Run in a fresh process so only this service registers its model."""
    load_service("maxitor.plugin_runner")
    write_core_graph()


if __name__ == "__main__":
    main()
