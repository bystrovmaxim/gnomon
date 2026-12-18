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

from .actions.follow_contract_action import FollowContractAction
from .actions.read_detail_action import ReadDetailAction
from .actions.read_diagram_action import ReadDiagramAction
from .actions.read_follow_anchor_action import ReadFollowAnchorAction
from .fixture_controller import FIXTURE, DiagramRefusalError, FixtureController
from .history.list_diagram_milestones_action import ListDiagramMilestonesAction
from .organization_auth import OrganizationAuthCoordinator
from .passport import read_passport


def create_app(jwks_url: str | None = None, *, store: FixtureController | None = None) -> FastAPI:
    """Create the same five read routes in each separately installed wheel."""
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
    connections = {FIXTURE: store if store is not None else FixtureController()}
    adapter.get(f"{prefix}/history/list_diagram_milestones", ListDiagramMilestonesAction, connections=connections)
    adapter.get(f"{prefix}/diagram", ReadDiagramAction, connections=connections)
    adapter.get(f"{prefix}/detail", ReadDetailAction, connections=connections)
    adapter.get(f"{prefix}/follow-contract", FollowContractAction)
    adapter.get(f"{prefix}/follow-anchor", ReadFollowAnchorAction, connections=connections)
    app = adapter.build()
    app.state.action_adapter = adapter

    @app.middleware("http")
    async def private(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.exception_handler(DiagramRefusalError)
    async def refused(_request: Request, error: DiagramRefusalError) -> JSONResponse:
        return JSONResponse({"error": "unavailable"}, status_code=error.status)

    @app.exception_handler(AccessDenied)
    async def denied(_request: Request, _error: AccessDenied) -> JSONResponse:
        return JSONResponse({"error": "forbidden"}, status_code=403)

    @app.exception_handler(ValidationError)
    async def malformed(_request: Request, _error: ValidationError) -> JSONResponse:
        return JSONResponse({"error": "invalid"}, status_code=422)

    return app
