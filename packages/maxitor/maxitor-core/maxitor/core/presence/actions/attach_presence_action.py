"""Attach a verified tab binding to the admitted channel."""

from typing import Literal, cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.common import storage
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from pydantic import Field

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
from aoa.fastapi import SocketChannelController


class AttachPresenceParams(OpenParams):
    binding: str = Field(min_length=96, max_length=96, repr=False)
    version: Literal[1]


@meta(description="Attach a verified tab binding to the admitted channel", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The admitted physical channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local presence")
@connection(CoreStorage, key=CORE_CONNECTION_KEY, description="Current organization membership")
class AttachPresenceAction(BaseAction[AttachPresenceParams, EmptyResult]):
    """Attach a verified tab binding to the admitted channel."""

    @summary_aspect("Attach a verified tab binding to the admitted channel")
    @context_requires(Ctx.User.user_id)
    async def presence_summary(
        self,
        params: AttachPresenceParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        account = str(ctx.get(Ctx.User.user_id))
        member = await storage(connections).organization_for(params.code, account)
        channel = registry.channels.get(socket)
        if not channel or member is None or member["id"] != channel.organization:
            registry.close(socket, 4403, "membership ended")
        elif registry.attach(socket, params.binding, member["user_id"], member["user_name"]):
            socket.send({"type": "attached", "version": 1, "follow": 1, "take_lead": 1, "pointers": 1, "preview": 1,
                         "windows": 1, "focus_scroll": 1, "attention": 1, "clock_ms": round(registry.clock() * 1000)})
        return EmptyResult()
