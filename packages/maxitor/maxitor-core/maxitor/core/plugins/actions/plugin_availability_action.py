"""Return only the booleans for one declared direct dependency."""

from __future__ import annotations

from typing import Any, cast

from maxitor.core.errors import OrganizationNotFoundError, SignInRefusedError
from maxitor.core.plugins.actions.check_plugin_caller_action import CallerParams, CallerResult, CheckPluginCallerAction
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.tree_builder import attachment_ids
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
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


class AvailabilityParams(BaseParams):
    organization: str = Field(pattern=ORGANIZATION_CODE)
    provider_id: str = Field(min_length=1, max_length=255)


class AvailabilityResult(BaseResult):
    available: bool
    attachments: dict[str, bool]


@meta(description="Read the availability of one declared provider", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(CheckPluginCallerAction, mode=UseCase.include, description="Check the original consumer")
@connection(PluginRegistryStorage, key=REGISTRY, description="Current declarations")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify caller")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Live tab authority")
class PluginAvailabilityAction(BaseAction[AvailabilityParams, AvailabilityResult]):
    @result_instance("caller", CallerResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve only the authenticated consumer in the requested organization")
    @context_requires("user.credential")
    async def consumer_aspect(
        self, params: AvailabilityParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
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

    @summary_aspect("Project direct declaration and attachment flags without reasons or inventory")
    async def availability_summary(
        self, params: AvailabilityParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> AvailabilityResult:
        _ = box
        caller = cast(CallerResult, state["caller"])
        declaration = next((d for d in caller.origin.needs if d.passport_id == params.provider_id), None)
        if not declaration:
            raise OrganizationNotFoundError("not_found")
        available = params.provider_id in caller.access.providers(caller.origin.passport_id)
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        if available and tokens.review_proof(caller.access.direct_periods(caller.origin)) != caller.claims["edges"]:
            raise SignInRefusedError("unauthorized")
        name = declaration.provider_name or (caller.access.by_id(params.provider_id).name if available else "")
        roots = attachment_ids(caller.origin.nodes, name) if name else {}
        shown = {n.full_name for n in caller.access.decision.visible}
        return AvailabilityResult(
            available=available, attachments={key: available and full in shown for key, full in roots.items()}
        )
