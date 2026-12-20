"""Resolve the live identities needed to route a declared reference."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError, SignInRefusedError
from maxitor.core.plugins.actions.check_plugin_caller_action import CallerParams, CallerResult, CheckPluginCallerAction
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor_plugin_sdk.references.declarations import target_compatible
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ReferenceProviderParams(BaseParams):
    organization: str = Field(pattern=ORGANIZATION_CODE)
    provider_id: str | None = Field(default=None, min_length=1, max_length=255)


class ReferenceProviderResult(BaseResult):
    organization_id: UUID
    consumer_organization_plugin_id: UUID
    owner_organization_plugin_id: UUID | None = None
    owner: str | None = None


@meta(description="Resolve one reviewed installation without exposing an inventory", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(CheckPluginCallerAction, mode=UseCase.include, description="Check the original consumer")
@connection(PluginRegistryStorage, key=REGISTRY, description="Current declarations")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify caller")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Live tab authority")
class ReferenceProviderAction(BaseAction[ReferenceProviderParams, ReferenceProviderResult]):
    @result_instance("caller", CallerResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve only the authenticated consumer in the requested organization")
    @context_requires("user.credential")
    async def consumer_aspect(
        self, params: ReferenceProviderParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            caller = await box.run(
                CheckPluginCallerAction,
                CallerParams(
                    token=cast(SecretStr, ctx.get("user.credential")), code=params.organization, organization=oid
                ),
                connections,
            )
        return {"caller": caller}

    @summary_aspect("Require the declared direct use and a compatible live owner before returning any route")
    async def provider_summary(
        self, params: ReferenceProviderParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> ReferenceProviderResult:
        _ = box, connections
        caller = cast(CallerResult, state["caller"])
        origin, access = caller.origin, caller.access
        if not origin.approved or not origin.references.uses or not origin.period:
            raise OrganizationNotFoundError("not_found")
        owner = None
        if params.provider_id:
            if params.provider_id not in access.providers(origin.passport_id):
                raise OrganizationNotFoundError("not_found")
            owner = access.by_id(params.provider_id)
            if not owner.approved or not owner.period or not any(
                use.owner == params.provider_id and target_compatible(origin.references, use, owner.references)
                for use in origin.references.uses
            ):
                raise OrganizationNotFoundError("not_found")
        return ReferenceProviderResult(
            organization_id=UUID(access.organization), consumer_organization_plugin_id=UUID(origin.installation),
            owner_organization_plugin_id=UUID(owner.installation) if owner else None, owner=owner.name if owner else None,
        )
