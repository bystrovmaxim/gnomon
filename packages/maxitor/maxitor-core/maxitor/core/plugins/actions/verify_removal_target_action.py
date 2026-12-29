"""Recheck one discovered installation before each short transaction on the claimed session."""

from datetime import datetime
from typing import Any, cast
from uuid import uuid4

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.inspect_removal_scope_action import (
    InspectRemovalScopeAction,
    InspectRemovalScopeParams,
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


class VerifyRemovalTargetParams(BaseParams):
    target: RemovalTarget = Field(description="Installer discovery identity captured before claiming")


class VerifyRemovalTargetResult(BaseResult):
    current: bool = Field(description="The original installation still owns this removal")
    changed_at: datetime = Field(description="Organization time under the transaction lock")
    picked_up: bool = Field(default=False, description="Whether a previous worker committed its pickup")
    tables: tuple[RemovalTableCoreEntity, ...] = Field(default=(), description="Complete verified physical order")


@meta(description="Guard and verify one removal on the claimed session", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Installer's current transaction")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Immutable reviewed packages")
@depends(InspectRemovalScopeAction, mode=UseCase.extend, description="Reconstruct all accepted releases on this transaction")
class VerifyRemovalTargetAction(BaseAction[VerifyRemovalTargetParams, VerifyRemovalTargetResult]):
    @result_instance("current", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("changed", datetime, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Lock deployment and organization, then reject lost or replaced identities")
    async def identity_aspect(
        self, params: VerifyRemovalTargetParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        target = params.target
        registry = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        changed = await registry.lock_removal(target.organization)
        row = await registry.removal_installation(target.organization, target.installation)
        current = bool(row and (
            row.organization_id, row.plugin_id, row.id, row.plugin_version_id, row.state.current_state,
        ) == (
            str(target.organization), str(target.plugin), str(target.installation), str(target.release), "removing",
        ))
        return {"current": current, "changed": changed}

    @summary_aspect("Stop on incomplete ownership, drift or unverifiable history")
    async def verify_summary(
        self, params: VerifyRemovalTargetParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> VerifyRemovalTargetResult:
        target = params.target
        changed = cast(datetime, state["changed"])
        if not state["current"]:
            return VerifyRemovalTargetResult(current=False, changed_at=changed)
        observed = await box.run(InspectRemovalScopeAction, InspectRemovalScopeParams(
            organization=target.organization, installation=target.installation, release=target.release,
            accepted=True, operation_id=uuid4(),
        ), connections)
        if not observed.verified or observed.passport_id != target.passport_id:
            raise ValueError("removal evidence changed")
        return VerifyRemovalTargetResult(
            current=True, changed_at=changed, tables=observed.tables, picked_up=observed.picked_up,
        )
