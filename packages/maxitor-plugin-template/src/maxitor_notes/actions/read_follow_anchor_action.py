"""Check one Notes anchor using the signed-in viewer's ordinary item and note reads."""

from typing import cast

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_notes.membership import item_access, member_organization_id
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage


class FollowAnchorParams(BaseParams):
    page: str = Field(pattern=r"^/items/[a-zA-Z0-9_-]{1,64}(/published)?$")
    anchor: str = Field(min_length=1, max_length=200)
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN)


class FollowAnchorResult(BaseResult):
    readable: bool


@meta(description="Check a shared anchor against the viewer's Notes page", domain=NotesDomain)
@check_roles(MemberRole)
@connection(NotesStorage, key=NOTES_CONNECTION_KEY, description="The plugin's own schema notes")
class ReadFollowAnchorAction(BaseAction[FollowAnchorParams, FollowAnchorResult]):
    @access_decide("Require current access to the item")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def item_access_decide(
        self, params: FollowAnchorParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        store = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        return await item_access(
            store, ctx.get("user.organization"), ctx.get(Ctx.User.user_id), params.page.split("/")[2]
        )

    @summary_aspect("Resolve the anchor in the viewer's snapshot")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def anchor_summary(
        self, params: FollowAnchorParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> FollowAnchorResult:
        store = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        user = str(ctx.get(Ctx.User.user_id))
        org = await member_organization_id(store, ctx.get("user.organization"), user)
        item = params.page.split("/")[2]
        if params.page.endswith("/published"):
            revision, notes = await store.published_notes(org, item, params.at)
            found = any(params.anchor == f"note:{note.id}" for note in notes)
        else:
            revision, changes = await store.draft(org, item, user, params.at)
            found = any(params.anchor == f"note:{change.note_id}" for change in changes)
        return FollowAnchorResult(readable=found or bool(revision and params.anchor == f"revision:{revision.number}"))
