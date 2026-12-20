"""Stage a held replacement or reopen the original gate under the caller's installation lock."""

from collections.abc import Callable
from typing import Any, cast

from maxitor.core.plugins.entities import PluginVersionCoreEntity
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class StageReferenceTransferResult(BaseResult):
    previous: ReferenceAdmissionCoreEntity | None = Field(description="Original held gate, absent on first adoption")
    selected: ReferenceAdmissionCoreEntity = Field(description="Held destination for the verified copy")
    previous_roles: tuple[str, ...] = Field(description="Source contracts to preserve")
    selected_roles: tuple[str, ...] = Field(description="Destination contracts to verify before activation")


class StageReferenceTransferParams(BaseParams):
    updated: str = Field(description="Original installation revision")
    previous: ReferenceParticipant | None = Field(description="Reviewed source, absent on first adoption")
    selected: ReferenceParticipant = Field(description="Reviewed replacement")
    rollback: StageReferenceTransferResult | None = Field(default=None, description="Reopen only after proving this copy is isolated")


@meta(description="Fence the reviewed source and protect the isolated destination throughout transfer", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Installer transaction holding the installation lock")
@connection(HandoverController, key="handover", description="Private operation and approved releases")
class StageReferenceTransferAction(BaseAction[StageReferenceTransferParams, StageReferenceTransferResult]):
    @cast(Callable[[Any], Any], result_instance("source", PluginVersionCoreEntity))
    @cast(Callable[[Any], Any], result_instance("target", PluginVersionCoreEntity))
    @regular_aspect("Lock both releases and verify the original activation before touching either gate")
    async def releases_aspect(self, params: StageReferenceTransferParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        scope = cast(HandoverController, connections["handover"]).scope
        current = await store.handover_installation(scope.organization, scope.installation)
        stale = (current.plugin_version_id, str(current.updated_at)) != (str(scope.source), params.updated)
        if not params.rollback and stale:
            raise ValueError("stale installation before staging")
        source = await store.handover_version(scope.source, current.plugin_id, lock=True)
        target = await store.handover_version(scope.target, current.plugin_id, lock=True)
        if params.rollback:
            if (
                stale or not target.schema_name or not source.schema_name
                or await store.reference_gates(target.schema_name, scope.organization) != (params.rollback.selected,)
            ):
                raise ValueError("unverified rollback isolation")
        elif not source.schema_name or not target.schema_name or target.sha256 != scope.digest or (
            params.previous and source.sha256 != params.previous.digest
        ):
            raise ValueError("unverified reference transfer")
        return {"source": source, "target": target}

    @summary_aspect("Copy under closed gates or release the unchanged original after a failed switch")
    async def gates_summary(self, params: StageReferenceTransferParams, state: BaseState, box: ToolsBox, connections: Connections) -> StageReferenceTransferResult:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        scope = control.scope
        source = cast(PluginVersionCoreEntity, state["source"])
        target = cast(PluginVersionCoreEntity, state["target"])
        left, right = cast(str, source.schema_name), cast(str, target.schema_name)
        if params.rollback:
            if not params.rollback.previous:
                raise ValueError("missing source gate")
            await store.open_reference_gate(left, params.rollback.previous)
            return params.rollback
        if not control.references:
            raise ValueError("missing reference maintenance binding")
        operation = control.references.operation_id
        before = params.previous.roles if params.previous else ()
        after = params.selected.roles
        prior = None
        if before:
            gates = await store.reference_gates(left, scope.organization)
            if len(gates) != 1 or gates[0].organization_plugin_id != scope.installation or gates[0].state.current_state != "open":
                raise ValueError("stale reference admission")
            await store.close_reference_gate(left, gates[0], operation)
            (prior,) = await store.reference_gates(left, scope.organization)
        await store.transfer_references(scope.organization, scope.installation, operation, source, target, before, after)
        (selected,) = await store.reference_gates(right, scope.organization)
        return StageReferenceTransferResult(previous=prior, selected=selected, previous_roles=before, selected_roles=after)
