"""Assemble an ordered form snapshot without raising the socket's frame limit."""

from base64 import b64decode
from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.previews import PREVIEWS
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import SocketChannelController


class PreviewParams(OpenParams):
    view: int = Field(ge=0)
    part: int = Field(ge=0, le=31)
    data: str = Field(max_length=3200, repr=False)
    complete: bool


@meta(description="Publish a preview of the active panel's controls", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The originating channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="The selected leader and page")
class PreviewAction(BaseAction[PreviewParams, EmptyResult]):
    @summary_aspect("Accept a complete preview from the active leader")
    async def preview_summary(
        self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EmptyResult:
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        socket = cast(SocketChannelController, connections["socket"])
        channel = registry.channels.get(socket)
        if not channel or not channel.binding or channel.view != params.view or not registry.shares_camera(channel.binding):
            return EmptyResult()
        tab = registry.tabs[channel.binding]
        if params.part == 0:
            tab.preview_parts.clear()
        if params.part != len(tab.preview_parts):
            tab.preview_parts.clear()
            return EmptyResult()
        tab.preview_parts.append(params.data)
        if params.complete:
            try:
                previews = PREVIEWS.validate_json(b64decode("".join(tab.preview_parts), validate=True))
            except ValueError:
                previews = {}
            tab.preview_parts.clear()
            if tab.previews != previews:
                tab.previews = {side: preview for side, preview in previews.items()}
                registry.wake_followers(tab)
        return EmptyResult()
