"""Publish the authorized page and read its roster changes."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.page_access import readable_page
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


class ReadPresenceParams(OpenParams):
    page: str = Field(min_length=1, max_length=1024, pattern=r"^/[^?#]*$")
    view: int = Field(ge=0)
    active: bool = False


@meta(description="Publish the authorized page and read its roster changes", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The admitted physical channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local presence")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Enabled navigation tree")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Current plugin list authorization")
class ReadPresenceAction(BaseAction[ReadPresenceParams, EmptyResult]):
    """Publish the authorized page and read its roster changes."""

    @summary_aspect("Publish the authorized page and read its roster changes")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def presence_summary(
        self,
        params: ReadPresenceParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
        activity = registry.activity_order() if params.active else 0
        channel = registry.channels.get(socket)
        if not channel or not channel.binding:
            registry.close(socket, 4409, "tab binding required")
            return EmptyResult()
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        member = await store.organization_for(params.code, account)
        if member is None or member["id"] != channel.organization or await store.account(account) is None:
            registry.close(socket, 4403, "membership ended")
            return EmptyResult()
        page = await readable_page(
            store,
            cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
            member,
            account,
            session,
            params.page,
        )
        registry.update(socket, page, params.view, activity)
        return EmptyResult()
