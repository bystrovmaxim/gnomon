"""Only the claimed installer may close the historical interval and free the marketplace slot."""

from datetime import datetime
from typing import cast

from maxitor.core.plugins.actions.verify_removal_target_action import (
    VerifyRemovalTargetAction,
    VerifyRemovalTargetParams,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class CompletePluginRemovalParams(BaseParams):
    target: RemovalTarget = Field(description="Exact installation to finalize")


class CompletePluginRemovalResult(BaseResult):
    completed_at: datetime | None = Field(default=None, description="History instant, absent if any table still has work")


@meta(description="Verify the whole frozen scope before recording removal", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Separate guarded final transaction")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Reviewed deployment packages")
@depends(VerifyRemovalTargetAction, mode=UseCase.include, description="Reconcile the claimed installation and storage order")
class CompletePluginRemovalAction(BaseAction[CompletePluginRemovalParams, CompletePluginRemovalResult]):
    @summary_aspect("Probe every table again before writing the terminal version")
    async def completion_summary(
        self, params: CompletePluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> CompletePluginRemovalResult:
        registry = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        evidence = await box.run(VerifyRemovalTargetAction, VerifyRemovalTargetParams(target=params.target), connections)
        if not evidence.current or not evidence.picked_up:
            raise ValueError("unclaimed installation")
        for table in evidence.tables:
            if await registry.has_removal_rows(params.target.organization, table):
                return CompletePluginRemovalResult()
        await registry.record_removal(params.target, evidence.changed_at, type(self).__name__, complete=True)
        return CompletePluginRemovalResult(completed_at=evidence.changed_at)
