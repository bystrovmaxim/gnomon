# packages/maxitor-plugin-template/src/maxitor_notes/app.py
"""
The plugin's backend: the application Maxitor runs as a process of its own, behind its gateway.

═══════════════════════════════════════════════════════════════════════════════
ARCHITECTURE / DATA FLOW
═══════════════════════════════════════════════════════════════════════════════

::

    gateway ──► /p/notes/api/{organization}/...  (the core's token in Authorization)
                   │
                   ▼
    OrganizationAuthCoordinator ── the token checked by the core's JWKS; the address's organization
                   │
                   ▼
    an action ── NotesStorage, one per call, from the pool opened in the lifespan

The process gets its settings from Maxitor, through its environment and nothing else: the address of the
plugin's database as its version's own role (``MAXITOR_PLUGIN_DSN``) and the address of the core's JWKS
(``MAXITOR_CORE_JWKS_URL``), through the gateway. Maxitor's runner starts it in a container of its own as
``uvicorn maxitor_notes.app:create_app --factory``.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.plugin_writer import verify_plugin
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.follow_guard import FollowGuard
from maxitor_plugin_sdk.references import (
    ReferenceAuthCoordinator,
    ReferenceRefusalError,
    reference_refusal,
    register_reference_routes,
)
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
from maxitor_notes.actions.add_item_action import AddItemAction
from maxitor_notes.actions.add_note_action import AddNoteAction
from maxitor_notes.actions.delete_note_action import DeleteNoteAction
from maxitor_notes.actions.edit_note_action import EditNoteAction
from maxitor_notes.actions.follow_contract_action import FollowContractAction
from maxitor_notes.actions.invitation_accepted_action import InvitationAcceptedAction
from maxitor_notes.actions.list_item_notes_action import ListItemNotesAction
from maxitor_notes.actions.list_items_action import ListItemsAction
from maxitor_notes.actions.list_note_authors_action import ListNoteAuthorsAction
from maxitor_notes.actions.list_note_draft_action import ListNoteDraftAction
from maxitor_notes.actions.list_published_notes_action import ListPublishedNotesAction
from maxitor_notes.actions.note_reference_access_action import NoteReferenceAccessAction
from maxitor_notes.actions.publish_notes_action import PublishNotesAction
from maxitor_notes.actions.read_follow_anchor_action import ReadFollowAnchorAction
from maxitor_notes.actions.rename_item_action import RenameItemAction
from maxitor_notes.actions.revert_note_change_action import RevertNoteChangeAction
from maxitor_notes.actions.rollback_publication_action import RollbackPublicationAction
from maxitor_notes.history.list_note_history_action import ListNoteHistoryAction
from maxitor_notes.history.note_milestone_card_action import NoteMilestoneCardAction
from maxitor_notes.notes_refusal_error import NotesRefusalError
from maxitor_notes.organization_auth_coordinator import OrganizationAuthCoordinator
from maxitor_notes.passport import INVITATION_RECEIVER, PASSPORT, read_passport
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


def create_app(
    dsn: str | None = None, jwks_url: str | None = None, *, machine: ActionProductMachine | None = None,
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
            writer.contract = verify_plugin(adapter, passport, PASSPORT, "maxitor-plugin-template")
        async with writer, PostgresPool(address, min_size=1, max_size=10) as pool:
            pools["notes"] = pool
            yield

    def open_storage() -> BaseResource:
        return NotesStorage(pool=pools["notes"])

    async def close_storage(storage: BaseResource) -> None:
        if isinstance(storage, NotesStorage):
            await storage.close()

    connections = {NOTES_CONNECTION_KEY: PerCallConnection(factory=open_storage, finalize=close_storage)}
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
        auth_coordinator=OrganizationAuthCoordinator(tokens),
        title=passport["title"],
        version=passport["version"],
    )
    writes = OrganizationAuthCoordinator(tokens, FollowGuard(keys, passport["id"]))
    prefix = f"/p/{passport['name']}/api/{{organization}}"
    adapter.post(f"{prefix}{INVITATION_RECEIVER}", InvitationAcceptedAction, connections=connections,
                 auth_coordinator=ReceiverAuthCoordinator.for_plugin(passport["id"], INVITATION_RECEIVER, keys))
    adapter.get(f"{prefix}/follow-anchor", ReadFollowAnchorAction, connections=connections)
    adapter.get(f"{prefix}/follow-contract", FollowContractAction)
    adapter.post(f"{prefix}/items", AddItemAction, connections=connections, auth_coordinator=writes)
    adapter.patch(f"{prefix}/items", RenameItemAction, connections=connections, auth_coordinator=writes)
    adapter.get(f"{prefix}/lists/list_items", ListItemsAction, connections=connections)
    adapter.post(f"{prefix}/notes", AddNoteAction, connections=connections, auth_coordinator=writes)
    adapter.patch(f"{prefix}/notes", EditNoteAction, connections=connections, auth_coordinator=writes)
    adapter.delete(f"{prefix}/notes/{{note_id}}", DeleteNoteAction, connections=connections, auth_coordinator=writes)
    adapter.delete(f"{prefix}/draft/{{note_id}}", RevertNoteChangeAction, connections=connections, auth_coordinator=writes)
    adapter.get(f"{prefix}/items/{{item_id}}/notes", ListItemNotesAction, connections=connections)
    adapter.get(f"{prefix}/lists/list_note_authors", ListNoteAuthorsAction, connections=connections)
    adapter.post(f"{prefix}/revisions", PublishNotesAction, connections=connections, auth_coordinator=writes)
    adapter.post(f"{prefix}/revisions/rollback", RollbackPublicationAction, connections=connections, auth_coordinator=writes)
    adapter.get(f"{prefix}/items/{{item_id}}/published", ListPublishedNotesAction, connections=connections)
    adapter.get(f"{prefix}/items/{{item_id}}/draft", ListNoteDraftAction, connections=connections)
    adapter.get(f"{prefix}/history/list_note_history", ListNoteHistoryAction, connections=connections)
    adapter.get(f"{prefix}/history/note_milestone_card", NoteMilestoneCardAction, connections=connections)
    # The core's time scale asks every action a page's history names at history/<action>: the pages' reading actions
    # answer their bars there, over a stretch.
    adapter.get(f"{prefix}/history/list_published_notes", ListPublishedNotesAction, connections=connections)
    adapter.get(f"{prefix}/history/list_note_draft", ListNoteDraftAction, connections=connections)
    register_reference_routes(
        adapter, passport=passport, storage=connections[NOTES_CONNECTION_KEY],
        auth=ReferenceAuthCoordinator.for_plugin(passport["id"], keys),
        targets={"note": NoteReferenceAccessAction}, panels=("/items/{item_id}/published",),
    )
    app = adapter.build(lifespan=lifespan)
    app.add_exception_handler(ReferenceRefusalError, reference_refusal)
    app.state.action_adapter = adapter

    @app.exception_handler(NotesRefusalError)
    async def refused(_request: Request, error: NotesRefusalError) -> JSONResponse:
        """A refusal of an action becomes its status and its reason, as the core's refusals do."""
        return JSONResponse(status_code=error.status, content=error.body)

    @app.exception_handler(ValidationError)
    async def malformed(_request: Request, error: ValidationError) -> JSONResponse:
        """A query parameter the action's params refuse — a moment not written as one — is 422, named, not a failure."""
        return JSONResponse(status_code=422, content={"error": "invalid", "fields": sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]})})

    @app.exception_handler(AccessDenied)
    async def denied(_request: Request, error: AccessDenied) -> JSONResponse:
        """A role the token lacks is 403; another organization's object is 404, as if it did not exist."""
        if error.verdict.gate == Gate.ACCESS_DECIDE:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return JSONResponse(status_code=403, content={"error": "forbidden"})

    return app
