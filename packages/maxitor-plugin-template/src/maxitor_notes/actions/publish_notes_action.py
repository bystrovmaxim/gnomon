# packages/maxitor-plugin-template/src/maxitor_notes/actions/publish_notes_action.py
"""
PublishNotesAction — a member publishes their whole draft as the item's next revision.

::

    POST /p/notes/api/{organization}/revisions {item_id, title, comment, release?, resolutions?}
        ├─ item_access_decide: the person is a member of {organization}, and the item is an item of it now
        └─ publish_summary: the organization's id again; the draft's conflicts found, or the revision written; the
           next number under the lock, the conflicts (409), or nothing to publish (409)
"""

from __future__ import annotations

from typing import Literal, cast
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
from maxitor_notes.events import NotesPublishedEvent
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.notes_refusal_error import NotesRefusalError
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


class PublishResolutionParams(BaseParams):
    """What the member chose for one conflict of their draft."""

    note_id: str = Field(min_length=1, max_length=64, description="The note whose conflict is resolved")
    choice: Literal["overwrite", "give_up"] = Field(description="Overwrite with the member's value, or give the change up")


class PublishNotesParams(BaseParams):
    """Which item, what the revision says, and what the member chose for each conflict."""

    item_id: str = Field(min_length=1, max_length=64, description="The item whose notes are published")
    title: str = Field(min_length=1, max_length=200, description="The revision's first line")
    comment: str = Field(min_length=1, max_length=2000, description="The revision's own words, shown under the time scale")
    release: str | None = Field(default=None, min_length=1, max_length=80, description="A release label; none when the revision carries none")
    resolutions: list[PublishResolutionParams] | None = Field(
        default=None, description="One choice per conflict; absent on the call that reads the conflicts"
    )


class PublishNotesResult(BaseResult):
    """The revision written."""

    number: int = Field(ge=1, description="The revision's number for its item")
    changed_at: str = Field(description="The change time, ISO 8601 with microseconds: the revision's moment")


@meta(description="Publish the member's whole draft as the item's next numbered revision", domain=NotesDomain)
@check_roles(MemberRole)
@depends(WriteNoteRevisionAction, mode=UseCase.include, description="Write the reviewed note set and its protections atomically")
@connection(NotesStorage, key=NOTES_CONNECTION_KEY, description="The plugin's own schema notes")
class PublishNotesAction(BaseAction[PublishNotesParams, PublishNotesResult]):
    """
    AI-CORE-BEGIN
    ROLE: Publish the member's draft as it is now under the next number.
    CONTRACT: The conflicts are found by value; while one has no choice the answer is the list and nothing is written.
    Numbers are consecutive per item; with nothing left to apply the answer is a refusal.
    INVARIANTS: A revision is written once and never changed; a change given up leaves the draft.
    AI-CORE-END
    """

    @access_decide("Require current membership and an item of the organization in the address")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def item_access_decide(self, params: PublishNotesParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        org = await storage.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        if org is None or not await storage.item_of(org, params.item_id):
            return FORBIDDEN_OBJECT
        return Allowed()

    @result_instance("request", WriteNoteRevisionParams, required=True)
    @regular_aspect("Bind the member's draft and current conflict choices to this organization")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def request_aspect(self, params: PublishNotesParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, WriteNoteRevisionParams]:
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        org = await storage.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        if org is None:
            raise AccessDenied(FORBIDDEN_OBJECT)
        return {"request": WriteNoteRevisionParams(
            organization_id=UUID(org), item_id=params.item_id, operation=type(self).__name__,
            title=params.title, comment=params.comment, release=params.release,
            resolutions=tuple((choice.note_id, choice.choice) for choice in params.resolutions or ()),
        )}

    @result_instance("organization", UUID, required=True)
    @result_instance("revision", WriteNoteRevisionResult, required=True)
    @regular_aspect("Commit the publication and lifetime changes together or roll back both")
    async def publish_aspect(self, params: PublishNotesParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, WriteNoteRevisionResult | UUID]:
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

    @summary_aspect("Report only a committed publication")
    @emits(NotesPublishedEvent)
    async def publish_summary(self, params: PublishNotesParams, state: BaseState, box: ToolsBox, connections: Connections) -> PublishNotesResult:
        revision = cast(WriteNoteRevisionResult, state["revision"])
        if not revision.published:
            raise NotesRefusalError("nothing_to_publish", 409, revision=revision.number)
        with organization_scope(str(state["organization"])):
            await box.info(Channel.business, "Notes published", NotesPublishedEvent())
        return PublishNotesResult(number=revision.number, changed_at=revision.changed_at)
