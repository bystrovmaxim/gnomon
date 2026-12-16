"""Export Event Log from its registered adapter without entering the application lifespan."""

from maxitor_plugin_sdk.events.export import export_graph, load_service, write_export

from maxitor_event_log.app import create_app
from maxitor_event_log.passport import read_passport


def main() -> None:
    """Discover internal actions as well as HTTP routes. No database or key server is contacted."""
    load_service("maxitor_event_log")
    passport = read_passport()
    app = create_app(dsn="postgresql://localhost/unused", jwks_url="https://example.invalid/jwks")
    adapter = app.state.action_adapter
    write_export(
        export_graph(
            adapter.machine.graph_coordinator,
            writer=passport["id"],
            capture=True,
            events=passport.get("events", {}),
            adapter=adapter,
            prefix=f"/p/{passport['name']}/api/{{organization}}",
        )
    )


if __name__ == "__main__":
    main()
