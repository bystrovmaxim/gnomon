# packages/maxitor-plugin-template/src/maxitor_notes/actions/rollback_publication_action.py
"""
RollbackPublicationAction — a member brings back the notes of a past publication as the item's next revision.

::

    POST /p/notes/api/{organization}/revisions/rollback {item_id, to_revision, title, comment}
        ├─ item_access_decide: the person is a member of {organization}, and the item is an item of it now
        └─ rollback_summary: the organization's id again; the notes of v<to_revision> published as the next number with
           back set, under the lock; a revision that is not older than the one in force is refused (422)
"""

from __future__ import annotations

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk.events.event_record import organization_scope
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_notes.actions.write_note_revision_action import (
    WriteNoteRevisionAction,
    WriteNoteRevisionParams,
    WriteNoteRevisionResult,
)
from maxitor_notes.events import PublicationRolledBackEvent
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


class RollbackPublicationParams(BaseParams):
    """Which item, which publication to bring back, and what the new revision says."""

    item_id: str = Field(min_length=1, max_length=64, description="The item whose notes are rolled back")
    to_revision: int = Field(ge=1, description="The number of the past revision whose notes are published again")
    title: str = Field(min_length=1, max_length=200, description="The new revision's first line: Back to v<number>")
    comment: str = Field(min_length=1, max_length=2000, description="Why, shown under the time scale when the rollback is in force")


class RollbackPublicationResult(BaseResult):
    """The revision written."""

    number: int = Field(ge=2, description="The new revision's number")
    back: int = Field(ge=1, description="The revision it brought back")
    changed_at: str = Field(description="The change time, ISO 8601 with microseconds: the revision's moment")


@meta(description="Publish the notes of a past revision again as the item's next revision", domain=NotesDomain)
@check_roles(MemberRole)
@depends(WriteNoteRevisionAction, mode=UseCase.include, description="Write the restored note set and its protections atomically")
@connection(NotesStorage, key=NOTES_CONNECTION_KEY, description="The plugin's own schema notes")
class RollbackPublicationAction(BaseAction[RollbackPublicationParams, RollbackPublicationResult]):
    """
    AI-CORE-BEGIN
    ROLE: Roll the published notes back to a past publication without losing anything.
    CONTRACT: The notes the past revision held become the published notes and the next revision is written with
        back_revision naming it; the revisions between stay in the history and on the scale; no draft is touched.
    INVARIANTS: A revision is written once and never changed; only a revision older than the one in force is brought back.
    AI-CORE-END
    """

    @access_decide("Require current membership and an item of the organization in the address")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def item_access_decide(self, params: RollbackPublicationParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        org = await storage.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        if org is None or not await storage.item_of(org, params.item_id):
            return FORBIDDEN_OBJECT
        return Allowed()

    @result_instance("request", WriteNoteRevisionParams, required=True)
    @regular_aspect("Bind the selected past publication to this item without the member's draft")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def request_aspect(self, params: RollbackPublicationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, WriteNoteRevisionParams]:
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        org = await storage.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        if org is None:
            raise AccessDenied(FORBIDDEN_OBJECT)
        return {"request": WriteNoteRevisionParams(
            organization_id=UUID(org), item_id=params.item_id, operation=type(self).__name__,
            title=params.title, comment=params.comment, back_revision=params.to_revision,
        )}

    @result_instance("organization", UUID, required=True)
    @result_instance("revision", WriteNoteRevisionResult, required=True)
    @regular_aspect("Commit the restoration and lifetime changes together or roll back both")
    async def rollback_aspect(self, params: RollbackPublicationParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, WriteNoteRevisionResult | UUID]:
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        request = cast(WriteNoteRevisionParams, state["request"])
        await storage.begin()
        try:
            revision = await box.run(WriteNoteRevisionAction, request, {NOTES_CONNECTION_KEY: storage})
            await storage.commit()
        except BaseException:
            await storage.rollback()
            raise
        return {"revision": revision, "organization": request.organization_id}

    @summary_aspect("Report only a committed restoration")
    @emits(PublicationRolledBackEvent)
    async def rollback_summary(self, params: RollbackPublicationParams, state: BaseState, box: ToolsBox, connections: Connections) -> RollbackPublicationResult:
        revision = cast(WriteNoteRevisionResult, state["revision"])
        with organization_scope(str(state["organization"])):
            await box.info(Channel.business, "Previous publication restored", PublicationRolledBackEvent())
        return RollbackPublicationResult(number=revision.number, back=params.to_revision, changed_at=revision.changed_at)
