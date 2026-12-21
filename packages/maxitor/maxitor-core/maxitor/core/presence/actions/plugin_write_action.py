"""Revalidate a verified plugin caller's tab at its data-changing action."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.domains import OrganizationDomain
from maxitor.core.errors import NotAllowedError
from maxitor.core.plugins.actions.check_plugin_caller_action import CallerParams, CheckPluginCallerAction
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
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
@connection(PluginRegistryStorage, key=REGISTRY, description="Current membership and enabled plugins")
@depends(CheckPluginCallerAction, mode=UseCase.include, description="Recheck the signed installation and writable tab")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Core-issued plugin tokens")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab write mode")
class PluginWriteAction(BaseAction[PluginWriteParams, EmptyResult]):
    @summary_aspect("Verify the audience, organization, membership and current write permission")
    async def write_summary(
        self, params: PluginWriteParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EmptyResult:
        claims = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).read(params.token)
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        if not claims or claims["org"] != params.organization or claims["aud"] != params.audience:
            raise NotAllowedError("invalid_plugin_token")
        async with store.read_period(params.organization) as oid:
            member = await store.organization_for(params.organization, claims["sub"])
            if not member or member["id"] != oid or ("administrator" in claims["roles"] and not member["is_admin"]):
                raise NotAllowedError("membership_required")
            await box.run(
                CheckPluginCallerAction,
                CallerParams(
                    token=SecretStr(params.token), code=params.organization, organization=oid,
                    delegated=claims.get("purpose") == "delegated", write=True,
                ),
                connections,
            )
        return EmptyResult()
