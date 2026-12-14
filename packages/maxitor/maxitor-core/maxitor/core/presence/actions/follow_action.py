"""Change the follow link from its authorized originating tab."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.page_access import follow_capable, readable_page
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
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


class FollowParams(OpenParams):
    request_id: str = Field(min_length=1, max_length=80)
    revision: int = Field(ge=0)
    target: str | None = Field(default=None, max_length=128)


@meta(description="Change the tab's outgoing follow link", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The originating channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="The current follow forest")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current organization and page access")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Authorized plugin lists")
class FollowAction(BaseAction[FollowParams, EmptyResult]):
    """Select a person on the authorized page or explicitly stop following."""

    @summary_aspect("Recheck the initiating tab and serialize the requested change")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def follow_summary(
        self, params: FollowParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        channel = registry.channels.get(socket)
        if not channel or not channel.binding:
            registry.close(socket, 4409, "tab binding required")
            return EmptyResult()
        tab = registry.tabs[channel.binding]
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        member = await store.organization_for(params.code, tab.account)
        if not member or member["id"] != tab.organization:
            registry.close(socket, 4403, "membership ended")
            return EmptyResult()
        page = tab.page
        if params.target is not None and (
            not page
            or not await readable_page(
                store,
                cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
                member,
                tab.account,
                tab.session,
                page,
            )
            or not await follow_capable(
                store,
                cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
                member,
                tab.account,
                tab.session,
                page,
            )
            or tab.page != page
        ):
            socket.send({"type": "follow_result", "request_id": params.request_id, "status": "unavailable"})
            return EmptyResult()
        registry.command(socket, params.target, params.revision, params.request_id)
        return EmptyResult()
