"""Export only the definitions loaded by the events package."""

import sys

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def main() -> None:
    """Loading maxitor_events registers its action, entity, domain and storage."""
    sys.stdout.write(create_node_graph_coordinator().to_json())


if __name__ == "__main__":
    main()
