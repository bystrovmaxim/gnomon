"""Admit a signed-in organization channel."""

import time
from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.common import storage
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.auth_coordinator import socket_expiration
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import ConnectionRefusalError, SocketChannelController


@meta(description="Admit a signed-in organization channel", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The admitted physical channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local presence")
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="Current organization membership")
class OpenPresenceAction(BaseAction[OpenParams, EmptyResult]):
    """Admit a signed-in organization channel."""

    @summary_aspect("Admit a signed-in organization channel")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def presence_summary(
        self,
        params: OpenParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
        member = await storage(connections).organization_for(params.code, account)
        if member is None or await storage(connections).account(account) is None:
            raise ConnectionRefusalError(4403, "membership required")
        registry.admit(socket, member["id"], account, session, socket_expiration.get() - time.time())
        return EmptyResult()
