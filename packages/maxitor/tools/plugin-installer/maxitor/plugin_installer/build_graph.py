# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/build_graph.py
"""
Build the installer's own graph and write it to standard output — the build command of the ``plugin-installer``
entry in ``graph-builder.toml``.

The installer is a service (constitution rule 60): it keeps its graph beside its code, built from its own modules
including internal actions and the installer's actions of the domain plugins.
"""

from __future__ import annotations

from maxitor.core.plugins.event_graph import write_core_graph
from maxitor_plugin_sdk.events.export import load_service


def main() -> None:
    """Run in a fresh process so only this service registers its model."""
    load_service("maxitor.plugin_installer")
    write_core_graph()


if __name__ == "__main__":
    main()
