"""Issue a short-lived credential only to the selected delivery worker."""

import hashlib
import re
from importlib.metadata import version
from typing import Any, cast

from maxitor.core.errors import SignInRefusedError
from maxitor.core.extension_api.delivery import TargetParams, TargetResult
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.check_delivery_access_action import CheckDeliveryAccessAction, DeliveryAccessParams
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import EventWriterRole
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class DeliveryTokenParams(BaseParams):
    generation: str = Field(pattern="^[a-f0-9]{32}$", description="Selected extension generation")
    target: TargetParams | None = Field(default=None, description="Stored queue identity or a readiness check")


@meta(description="Authorize one delivery from the active worker", domain=PluginsDomain)
@check_roles(EventWriterRole)
@depends(CheckDeliveryAccessAction, mode=UseCase.extend, description="Verify the original authority before dispatch or settlement")
@connection(EventIntakeController, key=INTAKE, description="Current events binding")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Active installations and service verifiers")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Web signing key")
class DeliveryTokenAction(BaseAction[DeliveryTokenParams, TargetResult]):
    @regular_aspect("Check the authenticated process, current key and extension generation")
    @context_requires(Ctx.User.user_id, "user.release", "user.process", "user.credential_tag")
    async def worker_aspect(
        self, params: DeliveryTokenParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        if (
            ctx.get(Ctx.User.user_id) != "core"
            or ctx.get("user.process") != "worker"
            or ctx.get("user.release") != version("maxitor")
        ):
            raise SignInRefusedError("unauthorized")
        digest = intake.process_digest("worker")
        verifier = await store.event_process_key("worker")
        if (
            not digest
            or not verifier
            or verifier.revoked_at
            or digest != verifier.key_hash
            or hashlib.sha256(digest.encode()).hexdigest() != ctx.get("user.credential_tag")
        ):
            raise SignInRefusedError("unauthorized")
        intake.verify_generation(params.generation)
        return {}

    @result_instance("status", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("authority", InstallationAuthority, required=False)  # type: ignore[untyped-decorator]
    @result_instance("receiver", str, required=False)  # type: ignore[untyped-decorator]
    @result_instance("code", str, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the original enabled period and the current approved input")
    async def scope_aspect(
        self, params: DeliveryTokenParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        target = params.target
        if target is None:
            return {"status": "ready"}
        access = await box.run(CheckDeliveryAccessAction, DeliveryAccessParams(target=target), {PLUGINS_CONNECTION_KEY: store})
        if access.status != "ready" or target.settlement:
            return {"status": access.status}
        if access.authority is None:
            return {"status": "incompatible"}
        return {"status": "dispatch", "code": access.code, "authority": access.authority, "receiver": access.receiver}

    @summary_aspect("Resolve the current backend and bind a token to that recipient")
    async def issue_summary(
        self, params: DeliveryTokenParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> TargetResult:
        _ = box
        target = params.target
        if not target or state["status"] != "dispatch":
            return TargetResult.model_validate({"status": state["status"]})
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        authority = cast(InstallationAuthority, state["authority"])
        process = await store.delivery_process(target.organization, str(authority.release))
        if not process or not process.address or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", process.address):
            return TargetResult(status="offline")
        active = process.plugin_version.entity
        if (not active or active.id != str(authority.release)
                or not active.plugin.entity or active.plugin.entity.passport_id != target.subscriber):
            return TargetResult(status="offline")
        cast(EventIntakeController, connections[INTAKE]).verify_generation(params.generation)
        token = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).issue_delivery(
            recipient=target.subscriber,
            release=active.id,
            organization=target.organization,
            code=str(state["code"]),
            generation=params.generation,
            receiver=str(state["receiver"]),
            grant=target.grant,
            authority=authority,
        )
        endpoint = f"{process.address}/p/{active.plugin.entity.name}/api/{state['code']}{state['receiver']}"
        return TargetResult(status="ready", endpoint=endpoint, release=active.id, token=token)
