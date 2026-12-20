"""Apply the same project visibility to edits, openings and blocker inspection."""

from typing import cast

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import AdministratorRole, MemberRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain
from .card_storage_wrapper import CardStorageWrapper
from .passport import SOURCE_TYPE


@meta(description="Resolve a source for its current reader or editor", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorageWrapper, key=ref.CONSUMER, description="Card transaction")
class CardAccessAction(BaseAction[ref.SourceAccessParams, ref.SourceAccessResult]):
    @summary_aspect("Projects are private to their creator and organization administrators")
    @context_requires("user.user_id", "user.roles")
    async def access_summary(self, params: ref.SourceAccessParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> ref.SourceAccessResult:
        store = cast(CardStorageWrapper, connections[ref.CONSUMER])
        cards = await store.cards(params.organization_id, params.source.key, lock=params.purpose == "edit")
        if not cards or cards[0].id != params.source.lifetime or params.source.type != SOURCE_TYPE:
            return ref.SourceAccessResult(allowed=False)
        if SOURCE_TYPE == "project" and str(cards[0].creator_id) != str(ctx.get("user.user_id")) and AdministratorRole not in ctx.get("user.roles"):
            return ref.SourceAccessResult(allowed=False)
        return ref.SourceAccessResult(allowed=True, title=cards[0].title)
