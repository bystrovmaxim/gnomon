"""Export the Dashboard from its registered adapter without entering the application lifespan."""

from maxitor_plugin_sdk.events.export import export_graph, load_service, write_export

from .app import create_app
from .passport import read_passport
from .provider_gateway import ProviderGatewayController


def main() -> None:
    """Discover internal actions as well as HTTP routes. No database or key server is contacted."""
    load_service(__package__)
    passport = read_passport()
    app = create_app(jwks_url="https://example.invalid/jwks", gateway=ProviderGatewayController("https://example.invalid"))
    adapter = app.state.action_adapter
    write_export(
        export_graph(
            adapter.machine.graph_coordinator,
            writer=passport["id"],
            capture=False,
            events=passport.get("events", {}),
            adapter=adapter,
            prefix=f"/p/{passport['name']}/api/{{organization}}",
        )
    )


if __name__ == "__main__":
    main()
