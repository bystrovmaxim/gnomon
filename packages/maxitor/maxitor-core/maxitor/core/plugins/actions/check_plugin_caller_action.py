"""Check the issuer, origin and active periods before exposing any connection information."""

from __future__ import annotations

from typing import Any, cast

from maxitor.core.errors import OrganizationNotFoundError, SignInRefusedError
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class CallerParams(BaseParams):
    token: SecretStr
    code: str
    organization: str
    delegated: bool = False
    write: bool = False


class CallerResult(BaseResult):
    access: LiveAccessResult
    origin: Selection
    claims: dict[str, Any] = Field(repr=False)


@meta(description="Verify the caller and its live membership", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Get current membership and direct periods")
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Locked selection")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Signed period evidence")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab")
class CheckPluginCallerAction(BaseAction[CallerParams, CallerResult]):
    @result_instance("claims", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Authenticate the original audience or the origin of a single hop")
    async def identity_aspect(
        self, params: CallerParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        claims = tokens.gateway_claims(params.token.get_secret_value(), params.code, delegated=params.delegated)
        account = None if claims["roles"] == ["service"] else claims["sub"]
        access = await box.run(
            ReadPluginAccessAction,
            AccessParams(organization=params.organization, account=account),
            {REGISTRY: connections[REGISTRY]},
        )
        return {"claims": claims, "access": access}

    @summary_aspect("Refuse stale membership, caller, approval, login and tab bindings")
    async def caller_summary(
        self, params: CallerParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> CallerResult:
        _ = box
        claims = cast(dict[str, Any], state["claims"])
        access = cast(LiveAccessResult, state["access"])
        identity = claims["source"] if params.delegated else claims["aud"]
        origin = access.by_id(identity)
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        if identity == JOURNAL_ID or origin.generation:
            raise OrganizationNotFoundError("not_found")
        if list(access.roles) != claims["roles"] or tokens.review_proof(access.identity(origin)) != claims["binding"]:
            raise SignInRefusedError("unauthorized")
        recipient = access.by_id(claims["aud"])
        expected = access.authorities[recipient.installation].model_dump(mode="json")
        if any(claims.get(name) != value for name, value in expected.items()):
            raise SignInRefusedError("unauthorized")
        if params.delegated and recipient.passport_id not in access.providers(origin.passport_id):
            raise OrganizationNotFoundError("not_found")
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        if access.roles != ("service",):
            registry.require_request(
                params.organization,
                claims["sub"],
                claims["sid"],
                claims.get("tab"),
                claims.get("tab_revision"),
                params.write,
            )
        return CallerResult(access=access, origin=origin, claims=claims)
