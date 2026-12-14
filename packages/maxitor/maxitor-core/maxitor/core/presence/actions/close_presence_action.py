"""Retire the closing channel generation."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import SocketChannelController


@meta(description="Retire the closing channel generation", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The admitted physical channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local presence")
class ClosePresenceAction(BaseAction[OpenParams, EmptyResult]):
    """Retire the closing channel generation."""

    @summary_aspect("Retire the closing channel generation")
    async def presence_summary(
        self,
        params: OpenParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        registry.disconnect(socket)
        return EmptyResult()
