"""Delete at most one table's first batch under the caller's claimed installer transaction."""

from typing import Any, cast

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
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

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RemovePluginBatchParams(BaseParams):
    target: RemovalTarget = Field(description="Exact installation accepted for removal")
    limit: int = Field(strict=True, gt=0, description="Maximum physical records per transaction")


class RemovePluginBatchResult(BaseResult):
    deleted: int = Field(ge=0, description="Rows affected by this single transaction, pending its owner's commit")


@meta(description="Delete a bounded batch from one verified installation", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Worker's pinned transaction")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Review the accepted release packages again")
@depends(VerifyRemovalTargetAction, mode=UseCase.include, description="Require unchanged scope and physical keys")
class RemovePluginBatchAction(BaseAction[RemovePluginBatchParams, RemovePluginBatchResult]):
    @result_instance("tables", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Revalidate the claimed installation and frozen physical order under both guards")
    async def inventory_aspect(
        self, params: RemovePluginBatchParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        review = await box.run(VerifyRemovalTargetAction, VerifyRemovalTargetParams(target=params.target), connections)
        if not review.current:
            raise ValueError("stale removal candidate")
        return {"tables": review.tables}

    @summary_aspect("Restart from the first remaining record without a persistent cursor")
    async def delete_summary(
        self, params: RemovePluginBatchParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> RemovePluginBatchResult:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        organization = params.target.organization
        for table in cast(tuple[RemovalTableCoreEntity, ...], state["tables"]):
            if await store.has_removal_rows(organization, table):
                deleted = await store.delete_removal_rows(organization, table, params.limit)
                return RemovePluginBatchResult(deleted=deleted)
        return RemovePluginBatchResult(deleted=0)
