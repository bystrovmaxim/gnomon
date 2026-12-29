"""One installer session owns the pair from pickup through final verification."""

from asyncio import sleep
from typing import Literal, cast

from maxitor.core.plugins.actions.complete_plugin_removal_action import (
    CompletePluginRemovalAction,
    CompletePluginRemovalParams,
)
from maxitor.core.plugins.actions.remove_plugin_batch_action import RemovePluginBatchAction, RemovePluginBatchParams
from maxitor.core.plugins.actions.verify_removal_target_action import (
    VerifyRemovalTargetAction,
    VerifyRemovalTargetParams,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugin_removal_resumed_event import PluginRemovalResumedEvent
from maxitor.core.plugins.plugin_removed_event import PluginRemovedEvent
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RunPluginRemovalParams(BaseParams):
    target: RemovalTarget = Field(description="Exact installation observed by discovery")


class RunPluginRemovalResult(BaseResult):
    outcome: Literal["busy", "stale", "removed"] = Field(description="Result of this claim attempt")


@meta(description="Run one organization plugin removal to verified completion", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Dedicated installer session and bounded transactions")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Immutable reviewed packages")
@depends(VerifyRemovalTargetAction, mode=UseCase.extend, description="Check the candidate before recording a pickup")
@depends(RemovePluginBatchAction, mode=UseCase.extend, description="Apply a single bounded deletion")
@depends(CompletePluginRemovalAction, mode=UseCase.extend, description="Independently verify and commit completion")
class RunPluginRemovalAction(BaseAction[RunPluginRemovalParams, RunPluginRemovalResult]):
    @summary_aspect("Keep one session claim across separate pickup, deletion and completion transactions")
    @context_requires("env.removal_batch_size", "env.removal_pause_ms")
    @emits(PluginRemovalResumedEvent, PluginRemovedEvent)
    async def run_summary(
        self, params: RunPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> RunPluginRemovalResult:
        registry = cast(PluginRegistryStorage, connections[REGISTRY])
        target = params.target
        batch = RemovePluginBatchParams(target=target, limit=ctx.get("env.removal_batch_size"))
        pause = int(ctx.get("env.removal_pause_ms")) / 1000
        async with registry.removal_claim(target.organization, target.plugin) as session:
            if session is None:
                return RunPluginRemovalResult(outcome="busy")
            bound = {REGISTRY: session, WHEELS_CONNECTION_KEY: connections[WHEELS_CONNECTION_KEY]}
            async with session.claim_transaction():
                first = await box.run(VerifyRemovalTargetAction, VerifyRemovalTargetParams(target=target), bound)
                if not first.current:
                    return RunPluginRemovalResult(outcome="stale")
                operation = "RemovalTakeover" if first.picked_up else "RemovalPickup"
                await session.record_removal(target, first.changed_at, operation)
            if first.picked_up:
                await box.info(
                    Channel.business, "Resumed removal of {%var.passport_id} in {%var.organization_id}",
                    PluginRemovalResumedEvent(
                        organization_id=str(target.organization), installation_id=str(target.installation),
                        passport_id=target.passport_id, occurred_at=first.changed_at.isoformat(),
                    ),
                )
            while True:
                async with session.claim_transaction():
                    result = await box.run(RemovePluginBatchAction, batch, bound)
                if result.deleted:
                    await sleep(pause)
                    continue
                async with session.claim_transaction():
                    final = await box.run(CompletePluginRemovalAction, CompletePluginRemovalParams(target=target), bound)
                if final.completed_at is not None:
                    break
        await box.info(
            Channel.business, "Removed {%var.passport_id} from {%var.organization_id}",
            PluginRemovedEvent(
                organization_id=str(target.organization), installation_id=str(target.installation),
                passport_id=target.passport_id, occurred_at=final.completed_at.isoformat(),
            ),
        )
        return RunPluginRemovalResult(outcome="removed")
