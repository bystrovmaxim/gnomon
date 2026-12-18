"""A read-only Maxitor plugin. The gateway owns membership and issues short-lived credentials."""

import os
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.roles import CORE_ROLES
from pydantic import ValidationError

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.fastapi import FastApiAdapter

from .actions.read_item_action import ReadItemAction
from .organization_auth import OrganizationAuthCoordinator
from .passport import read_passport
from .provider_gateway import ItemUnavailableError, ProviderGatewayController


def create_app(jwks_url: str | None = None, *, gateway: ProviderGatewayController | None = None) -> FastAPI:
    """Read one accessible item through the optional provider."""
    passport = read_passport()
    tokens = JwtAuthCoordinator(
        jwks_url=jwks_url or os.environ["MAXITOR_CORE_JWKS_URL"], algorithm="EdDSA", audience=passport["id"],
        issuer="maxitor", role_registry=CORE_ROLES, session_id_claim="sid",
    )
    adapter = FastApiAdapter(
        machine=EventMachine().machine, auth_coordinator=OrganizationAuthCoordinator(tokens), title=passport["title"],
        version=passport["version"],
    )
    prefix = f"/p/{passport['name']}/api/{{organization}}"
    provider = gateway if gateway is not None else ProviderGatewayController(os.environ["MAXITOR_GATEWAY_URL"])
    adapter.get(f"{prefix}/item", ReadItemAction, connections={"provider": provider})
    app = adapter.build()
    app.state.action_adapter = adapter

    @app.middleware("http")
    async def private(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(ItemUnavailableError)
    async def refused(_request: Request, error: ItemUnavailableError) -> JSONResponse:
        return JSONResponse({"error": "unavailable"}, status_code=error.status)

    @app.exception_handler(AccessDenied)
    async def denied(_request: Request, _error: AccessDenied) -> JSONResponse:
        return JSONResponse({"error": "forbidden"}, status_code=403)

    @app.exception_handler(ValidationError)
    async def malformed(_request: Request, _error: ValidationError) -> JSONResponse:
        return JSONResponse({"error": "invalid"}, status_code=422)

    return app
