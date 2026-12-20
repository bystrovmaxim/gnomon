"""Resolve an authorized live note in the same transaction as the SDK lifetime check."""

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk.references import OWNER, ReferenceAccessParams, ReferenceAccessResult, ReferencePanel
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_notes.notes_domain import NotesDomain
from maxitor_notes.storage.notes_storage_wrapper import NotesStorageWrapper


@meta(description="Check current Notes membership and a published note's item for use or reading", domain=NotesDomain)
@check_roles(MemberRole)
@connection(NotesStorageWrapper, key=OWNER, description="The owner transaction with admission already held")
class NoteReferenceAccessAction(BaseAction[ReferenceAccessParams, ReferenceAccessResult]):
    @access_decide("Require the organization's current account and a canonical Notes public key")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def member_access_decide(self, params: ReferenceAccessParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        if params.target_type != "note":
            return FORBIDDEN_OBJECT
        try:
            key = UUID(params.target_key)
        except ValueError:
            return FORBIDDEN_OBJECT
        if str(key) != params.target_key:
            return FORBIDDEN_OBJECT
        store = cast(NotesStorageWrapper, connections[OWNER])
        org = await store.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        return Allowed() if org == str(params.organization_id) else FORBIDDEN_OBJECT

    @result_instance("readable", bool, required=True)
    @regular_aspect("Serialize with publication and recheck membership before reading any note")
    @context_requires(Ctx.User.user_id, "user.organization")
    async def member_aspect(self, params: ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, bool]:
        store = cast(NotesStorageWrapper, connections[OWNER])
        await store.lock_publication_clock(str(params.organization_id))
        org = await store.organization_of(str(ctx.get("user.organization")), str(ctx.get(Ctx.User.user_id)))
        return {"readable": org == str(params.organization_id)}

    @summary_aspect("Return an internal Published destination only for an open request on a live item")
    async def access_summary(self, params: ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceAccessResult:
        if not state["readable"]:
            return ReferenceAccessResult(allowed=False)
        store = cast(NotesStorageWrapper, connections[OWNER])
        note = await store.published_target(params.organization_id, UUID(params.target_key))
        if note is None or not await store.item_of(str(params.organization_id), note.item_id):
            return ReferenceAccessResult(allowed=False)
        panel = None
        if params.purpose == "open":
            panel = ReferencePanel(path=f"/items/{note.item_id}/published", query={"note": note.id})
        return ReferenceAccessResult(allowed=True, panel=panel)
