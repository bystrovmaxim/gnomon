"""Revalidate a verified plugin caller's tab at its data-changing action."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.domains import OrganizationDomain
from maxitor.core.errors import NotAllowedError
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from pydantic import Field

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PluginWriteParams(BaseParams):
    token: str = Field(min_length=1, max_length=4096, repr=False)
    organization: str
    audience: str


@meta(description="Authorize a data-changing plugin action against live tab state", domain=OrganizationDomain)
@check_roles(GuestRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current membership and enabled plugins")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Core-issued plugin tokens")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab write mode")
class PluginWriteAction(BaseAction[PluginWriteParams, EmptyResult]):
    @summary_aspect("Verify the audience, organization, membership and current write permission")
    async def write_summary(
        self, params: PluginWriteParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EmptyResult:
        claims = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).read(params.token)
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        if not claims or claims["org"] != params.organization or claims["aud"] != params.audience:
            raise NotAllowedError("invalid_plugin_token")
        member = await store.organization_for(params.organization, claims["sub"])
        if not member or ("administrator" in claims["roles"] and not member["is_admin"]):
            raise NotAllowedError("membership_required")
        enabled = await store.enabled_plugins(member["id"])
        if not any(p["passport_id"] == params.audience for p in enabled):
            raise NotAllowedError("plugin_disabled")
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).require_write(
            member["id"], claims["sub"], claims["sid"], claims.get("tab", ""), claims.get("tab_revision", -1)
        )
        return EmptyResult()
