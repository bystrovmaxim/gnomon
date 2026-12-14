"""Issue an organization tab binding through the signed-in outer frame."""

from typing import cast

from maxitor.core.actions.common import storage
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class TabBindingResult(BaseResult):
    """Private context for a single outer frame."""

    binding: str = Field(description="Opaque tab binding scoped to this login and organization", repr=False)


@meta(description="Issue a presence binding for a signed-in organization tab", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="Current account and organization membership")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local tab bindings")
class IssueTabBindingAction(BaseAction[OpenParams, TabBindingResult]):
    """
    AI-CORE-BEGIN
    ROLE: Give a signed-in frame its independent tab binding.
    CONTRACT: Authorize current membership and derive identity from the verified session.
    INVARIANTS: No channel slot, page grant or follow link is created by this action.
    AI-CORE-END
    """

    @access_decide("Require a live account and active organization membership")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def membership_access_decide(
        self, params: OpenParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        account = str(ctx.get(Ctx.User.user_id))
        store = storage(connections)
        if not ctx.get(Ctx.User.session_id) or await store.account(account) is None:
            return FORBIDDEN_OBJECT
        member = await store.organization_for(params.code, account)
        return Allowed() if member is not None else FORBIDDEN_OBJECT

    @summary_aspect("Issue a private binding to the verified account in this organization")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def binding_summary(
        self, params: OpenParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> TabBindingResult:
        account = str(ctx.get(Ctx.User.user_id))
        member = await storage(connections).organization_for(params.code, account)
        if member is None:
            raise AccessDenied(FORBIDDEN_OBJECT)
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        if ctx.get(Ctx.User.session_id) in registry.revoked:
            raise AccessDenied(FORBIDDEN_OBJECT)
        return TabBindingResult(binding=registry.issue(member["id"], account, str(ctx.get(Ctx.User.session_id))))
