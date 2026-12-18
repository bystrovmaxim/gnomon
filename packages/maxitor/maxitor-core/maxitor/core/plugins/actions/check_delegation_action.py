"""A backend receives only a live yes or a refusal."""

from typing import cast

from maxitor.core.errors import SignInRefusedError
from maxitor.core.plugins.actions.exchange_token_action import AuthorizeDelegationAction, DirectParams, RouteParams
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class VerifyDelegationParams(RouteParams):
    release: str = Field(min_length=1, max_length=128)


class AcceptedDelegationResult(BaseResult):
    accepted: bool


@meta(description="Recheck a delegated request at the selected provider", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(AuthorizeDelegationAction, mode=UseCase.include, description="Validate the actual method and target")
@connection(PluginRegistryStorage, key=REGISTRY, description="Current registry")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify delegation")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Live tab")
class CheckDelegationAction(BaseAction[VerifyDelegationParams, AcceptedDelegationResult]):
    @summary_aspect("Verify the proof against the current receiver and exact backend request")
    @context_requires("user.credential")
    async def check_summary(
        self,
        params: VerifyDelegationParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> AcceptedDelegationResult:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            await box.run(
                AuthorizeDelegationAction,
                DirectParams(
                    **params.model_dump(exclude={"release"}),
                    recipient=params.release,
                    locked=oid,
                    kind="backend",
                    token=cast(SecretStr, ctx.get("user.credential")),
                    write=params.method not in ("GET", "HEAD", "OPTIONS"),
                ),
                connections,
            )
        return AcceptedDelegationResult(accepted=True)
