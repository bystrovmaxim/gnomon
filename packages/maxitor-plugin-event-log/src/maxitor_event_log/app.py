"""Event Log uses the standard plugin adapter and a private worker receiver."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from maxitor_plugin_sdk.events.journal_policy import PATH
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.plugin_writer import verify_plugin
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.roles import CORE_ROLES
from pydantic import ValidationError

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import Gate
from aoa.action_machine.resources.base_resource import BaseResource
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.fastapi import FastApiAdapter
from maxitor_event_log.actions.follow_contract_action import FollowContractAction
from maxitor_event_log.actions.list_event_entries_action import ListEventEntriesAction
from maxitor_event_log.actions.organization_event_action import OrganizationEventAction
from maxitor_event_log.cursor_controller import CURSORS, CursorController
from maxitor_event_log.history.event_log_bars_action import EventLogBarsAction
from maxitor_event_log.history.event_milestone_card_action import EventMilestoneCardAction
from maxitor_event_log.history.list_event_milestones_action import ListEventMilestonesAction
from maxitor_event_log.journal_auth_coordinator import JournalAuthCoordinator
from maxitor_event_log.passport import PASSPORT, read_passport
from maxitor_event_log.storage.event_log_storage import JOURNAL, EventLogStorage


def create_app(
    dsn: str | None = None,
    jwks_url: str | None = None,
    *,
    machine: ActionProductMachine | None = None,
) -> FastAPI:
    """
    AI-CORE-BEGIN
    ROLE: Build the plugin's backend.
    CONTRACT: ``dsn`` defaults to ``$MAXITOR_PLUGIN_DSN``, ``jwks_url`` to ``$MAXITOR_CORE_JWKS_URL``;
    every route lies under ``/p/<name>/api/{organization}`` and is an action.
    INVARIANTS: Accepts only the core's EdDSA token issued for this plugin's id, with the core's roles; one storage per
        call, from one pool.
    AI-CORE-END
    """
    passport = read_passport()
    address = dsn or os.environ["MAXITOR_PLUGIN_DSN"]
    keys = jwks_url or os.environ["MAXITOR_CORE_JWKS_URL"]
    pools: dict[str, PostgresPool] = {}
    settings = WriterSettings.plugin(passport["id"], passport["version"]) if machine is None else None
    writer = EventMachine(settings=settings, machine=machine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if machine is None:
            writer.contract = verify_plugin(adapter, passport, PASSPORT, "maxitor-plugin-event-log")
        async with writer, PostgresPool(address, min_size=1, max_size=10) as pool:
            pools["event_log"] = pool
            yield

    def open_storage() -> BaseResource:
        return EventLogStorage(pool=pools["event_log"])

    async def close_storage(storage: BaseResource) -> None:
        if isinstance(storage, EventLogStorage):
            await storage.close()

    connections = {JOURNAL: PerCallConnection(factory=open_storage, finalize=close_storage)}
    tokens = JwtAuthCoordinator(
        jwks_url=keys,
        algorithm="EdDSA",
        audience=passport["id"],
        issuer="maxitor",
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )
    adapter = FastApiAdapter(
        machine=writer.machine,
        auth_coordinator=JournalAuthCoordinator(tokens, keys),
        title=passport["title"],
        version=passport["version"],
    )

    prefix = f"/p/{passport['name']}/api/{{organization}}"
    adapter.get(f"{prefix}/follow-contract", FollowContractAction, auth_coordinator=tokens)
    adapter.post(
        f"{prefix}{PATH}",
        OrganizationEventAction,
        connections=connections,
        auth_coordinator=ReceiverAuthCoordinator.for_plugin(passport["id"], PATH, keys),
    )
    adapter.get(f"{prefix}/entries", ListEventEntriesAction, connections={**connections, CURSORS: CursorController()})
    adapter.get(f"{prefix}/history/event_log_bars", EventLogBarsAction, connections=connections)
    adapter.get(f"{prefix}/history/list_event_milestones", ListEventMilestonesAction, connections=connections)
    adapter.get(f"{prefix}/history/event_milestone_card", EventMilestoneCardAction, connections=connections)
    app = adapter.build(lifespan=lifespan)
    app.state.action_adapter = adapter

    @app.exception_handler(ValidationError)
    async def malformed(_request: Request, error: ValidationError) -> JSONResponse:
        """A query parameter the action's params refuse — a moment not written as one — is 422, named, not a failure."""
        return JSONResponse(
            status_code=422,
            content={
                "error": "invalid",
                "fields": sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]}),
            },
        )

    @app.exception_handler(AccessDenied)
    async def denied(_request: Request, error: AccessDenied) -> JSONResponse:
        """A role the token lacks is 403; another organization's object is 404, as if it did not exist."""
        if error.verdict.gate == Gate.ACCESS_DECIDE:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return JSONResponse(status_code=403, content={"error": "forbidden"})

    return app
