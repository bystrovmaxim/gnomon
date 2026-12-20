"""Recheck the proposal and its copy while the selection and event inventory remain locked."""

from collections.abc import Callable
from typing import Any, cast
from uuid import UUID

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.review_handover_action import (
    ReviewHandoverAction,
    ReviewHandoverParams,
    ReviewHandoverResult,
)
from maxitor.core.plugins.actions.review_plugin_change_action import Effects
from maxitor.core.plugins.actions.stage_reference_transfer_action import StageReferenceTransferResult
from maxitor.core.plugins.entities import PluginVersionCoreEntity
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.events.sender import Drain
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


class RecheckHandoverParams(BaseParams):
    updated: str = Field(description="Reviewed installation revision")
    proof: Drain = Field(description="Current writer pause")
    expected: tuple[BaseParams, UUID | None, tuple[Effects, ...], tuple[str, ...]] = Field(description="Approved changes and queue evidence")
    staged: StageReferenceTransferResult | None = Field(description="Closed reference gates when protected objects were copied")


class RecheckHandoverResult(BaseResult):
    decision: ReviewHandoverResult = Field(description="Current decision under the final lock")
    schema_name: str | None = Field(description="Destination to open only after the activation succeeds")


@meta(description="Compare the current writer, release, pending events and protected copy to the approved change", domain=PluginsDomain)
@check_roles(InstallerRole)
@depends(ReviewHandoverAction, mode=UseCase.include, description="Recalculate the proposal on the transaction changing the selection")
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Installer transaction under the final organization lock")
@connection(EventIntakeController, key=INTAKE, description="Current event queue inspection")
@connection(HandoverController, key="handover", description="Reviewed installation and paused writer")
class RecheckHandoverAction(BaseAction[RecheckHandoverParams, RecheckHandoverResult]):
    @cast(Callable[[Any], Any], result_instance("source", PluginVersionCoreEntity))
    @cast(Callable[[Any], Any], result_instance("target", PluginVersionCoreEntity))
    @cast(Callable[[Any], Any], result_instance("decision", ReviewHandoverResult))
    @regular_aspect("Reject a changed activation, writer or replacement before comparing the approved effects")
    async def decision_aspect(self, params: RecheckHandoverParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        scope = control.scope
        current = await store.handover_installation(scope.organization, scope.installation)
        if (
            current.plugin_version_id != str(scope.source)
            or str(current.updated_at) != params.updated
            or not await control.control.valid(params.proof)
        ):
            raise ValueError("stale installation or writer confirmation")
        source = await store.handover_version(scope.source, current.plugin_id, lock=True)
        target = await store.handover_version(scope.target, current.plugin_id, lock=True)
        if target.sha256 != scope.digest or not target.plugin.entity:
            raise ValueError("stale target")
        journal = target.plugin.entity.passport_id == JOURNAL_ID
        grant = await control.approval(scope) if journal else None
        proposal = ReviewHandoverParams(
            organization=scope.organization, installation=current.id, version=target.id, generation=grant,
            peer_approval=None if journal else await control.peer_approval(scope),
        )
        decision = await box.run(ReviewHandoverAction, proposal, {REGISTRY: store, INTAKE: connections[INTAKE]})
        if not decision.pending.blocked and (scope, grant, decision.review.effects, decision.pending.evidence) != params.expected:
            raise ValueError("stale handover effects")
        return {"source": source, "target": target, "decision": decision}

    @summary_aspect("Verify an isolated reference copy or copy an ordinary release before activation")
    async def copy_summary(self, params: RecheckHandoverParams, state: BaseState, box: ToolsBox, connections: Connections) -> RecheckHandoverResult:
        decision = cast(ReviewHandoverResult, state["decision"])
        if decision.pending.blocked:
            return RecheckHandoverResult(decision=decision, schema_name=None)
        source = cast(PluginVersionCoreEntity, state["source"])
        target = cast(PluginVersionCoreEntity, state["target"])
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        scope = control.scope
        stage = params.staged
        if stage:
            if not control.references or not target.schema_name or not source.schema_name:
                raise ValueError("missing reference gate")
            if stage.previous and await store.reference_gates(source.schema_name, scope.organization) != (stage.previous,):
                raise ValueError("stale reference source gate")
            await store.transfer_references(
                scope.organization, scope.installation, control.references.operation_id, source, target,
                stage.previous_roles, stage.selected_roles, verify_only=True,
            )
        else:
            await store.copy_organization(scope.organization, source, target)
        return RecheckHandoverResult(decision=decision, schema_name=target.schema_name)
