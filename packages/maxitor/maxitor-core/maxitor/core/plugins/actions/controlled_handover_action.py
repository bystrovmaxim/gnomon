"""Confirm outgoing work and validate all incoming events before activation."""

from __future__ import annotations

from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.recheck_handover_action import RecheckHandoverAction, RecheckHandoverParams
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.actions.review_handover_action import ReviewHandoverAction, ReviewHandoverParams
from maxitor.core.plugins.actions.stage_reference_transfer_action import (
    StageReferenceTransferAction,
    StageReferenceTransferParams,
)
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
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


class HandoverParams(BaseParams):
    organization: UUID = Field(description="Organization whose selection changes")
    installation: UUID = Field(description="Continuous installation")
    source: UUID = Field(description="Expected active version")
    target: UUID = Field(description="Already prepared version")
    digest: str = Field(pattern="^[0-9a-f]{64}$", description="Reviewed replacement wheel")


class HandoverResult(BaseResult):
    switched: bool = Field(description="The installation now runs the target")
    blocked: dict[str, int] = Field(default_factory=dict, description="Incompatible pending types and counts")


@meta(description="Switch a prepared compatible fixture after confirming all outgoing facts", domain=PluginsDomain)
@check_roles(InstallerRole)
@depends(ReviewHandoverAction, mode=UseCase.extend, description="Check the replacement before pausing the sender")
@depends(StageReferenceTransferAction, mode=UseCase.extend, description="Fence or restore the protected source in the caller's transaction")
@depends(RecheckHandoverAction, mode=UseCase.extend, description="Recheck the reviewed change and copy under the final lock")
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Commit the coverage delta with the selection")
@connection(PluginRegistryStorage, key=REGISTRY, description="Installer-owned version data and selection")
@connection(EventIntakeController, key=INTAKE, description="Inspect pending inputs in the live events binding")
@connection(HandoverController, key="handover", description="Private control scoped to this version change")
class ControlledHandoverAction(BaseAction[HandoverParams, HandoverResult]):
    @result_instance("transition", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("updated", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("review", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("done", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve both releases before closing admission on the old installation")
    async def prepare_aspect(
        self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        control = cast(HandoverController, connections["handover"])
        control.authorize(params)
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.transaction():
            await store.deployment_guard()
            await store.lifecycle_guard(str(params.organization), exclusive=False)
            current = await store.handover_installation(params.organization, params.installation)
            if (current.organization_id, current.id, current.state.current_state) != (
                str(params.organization), str(params.installation), "enabled",
            ):
                raise ValueError("installation unavailable")
            target = await store.handover_version(params.target, current.plugin_id)
            if target.sha256 != params.digest:
                raise ValueError("target changed")
            if current.plugin_version_id == str(params.target) and control.committed:
                return {"done": True, "updated": "", "review": (), "blocked": {}, "transition": ()}
            if current.plugin_version_id != str(params.source):
                raise ValueError("source changed")
            await store.handover_version(params.source, current.plugin_id)
            journal = target.plugin.entity and target.plugin.entity.passport_id == JOURNAL_ID
            grant = await control.approval(params) if journal else None
            proposal = ReviewHandoverParams(
                organization=params.organization, installation=current.id, version=target.id, generation=grant,
                peer_approval=None if journal else await control.peer_approval(params),
            )
            decision = await box.run(
                ReviewHandoverAction, proposal, {REGISTRY: store, INTAKE: connections[INTAKE]},
            )
            review, pending = decision.review, decision.pending
            before = next(s for s in review.selections if s.installation == current.id)
            transition = (before, review.candidate) if review.candidate.references.version else ()
            if transition and control.references is None and not pending.blocked:
                raise ValueError("missing reference maintenance binding")
            return {
                "done": False, "updated": str(current.updated_at),
                "review": (params, grant, review.effects, pending.evidence), "blocked": pending.blocked,
                "transition": transition,
            }

    @result_instance("plan", StageReferenceTransferParams, required=False)  # type: ignore[untyped-decorator]
    @result_instance("blocked", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("updated", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("review", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("done", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Capture the exact release, wheel and period required of each isolated backend")
    async def participants_aspect(self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan = None
        if state["transition"]:
            parties = []
            before, after = cast(tuple[Selection, Selection], state["transition"])
            if not before.period:
                raise ValueError("missing source authority period")
            for row in (before, after):
                roles: tuple[Literal["owner", "consumer"], ...] = ()
                if row.references.targets:
                    roles += ("owner",)
                if row.references.uses:
                    roles += ("consumer",)
                parties.append(ReferenceParticipant(
                    params.organization, params.installation, UUID(row.version_id), row.digest, before.period, roles,
                ) if roles else None)
            selected = parties[1]
            if not selected:
                raise ValueError("missing reference maintenance binding")
            plan = StageReferenceTransferParams(previous=parties[0], selected=selected, updated=cast(str, state["updated"]))
        return {
            "plan": plan, "updated": state["updated"], "review": state["review"],
            "done": state["done"], "blocked": state["blocked"],
        }

    # The pause encloses both transactions and the inventory check between them.
    @summary_aspect("Keep the writer paused through staging, final activation and any required rollback")
    async def switch_summary(self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections) -> HandoverResult:
        if state["done"]:
            return HandoverResult(switched=True)
        if state["blocked"]:
            return HandoverResult(switched=False, blocked=cast(dict[str, int], state["blocked"]))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        sender = control.control
        transfer = control.references if state["plan"] else None
        key = str(params.organization)
        staged = None
        resources: Connections = {REGISTRY: store, "handover": control}
        proof = await sender.pause(key, str(uuid4()), control.timeout)
        try:
            if transfer:
                plan = cast(StageReferenceTransferParams, state["plan"])
                if not plan.previous and (
                    not transfer.drain_legacy or not transfer.still_drained or not transfer.finish or not await transfer.drain_legacy()
                ):
                    raise ValueError("legacy reference writers not drained")
                async with store.transaction():
                    await store.deployment_guard(organization=key)
                    await store.lock_reference_gate(params.organization, params.installation)
                    copy = await box.run(StageReferenceTransferAction, plan, resources)
                staged = copy
                await control.verify_stage(
                    params,
                    ReferenceDomainInventoryParams(
                        participant=cast(ReferenceParticipant, plan.previous), operation_id=transfer.operation_id,
                        epoch=staged.previous.admission_epoch,
                    ) if staged.previous else None,
                    ReferenceDomainInventoryParams(
                        participant=plan.selected, operation_id=transfer.operation_id, epoch=staged.selected.admission_epoch,
                    ),
                )
            async with store.transaction():
                await store.deployment_guard(organization=key)
                if transfer:
                    await store.lock_reference_gate(params.organization, params.installation)
                changed = await store.organization_lock(key)
                control.authorize(params)
                confirmed = await box.run(
                    RecheckHandoverAction,
                    RecheckHandoverParams(
                        updated=cast(str, state["updated"]), proof=proof, expected=cast(tuple[Any, ...], state["review"]), staged=staged,
                    ),
                    {**resources, INTAKE: connections[INTAKE]},
                )
                review, pending = confirmed.decision.review, confirmed.decision.pending
                if pending.blocked:
                    return HandoverResult(switched=False, blocked=pending.blocked)
                control.authorize(params)
                if not await sender.valid(proof):
                    raise ValueError("writer restarted during copy")
                await store.update(
                    "organization_plugin",
                    {"organization_id": key, "id": str(params.installation)},
                    {"plugin_version_id": str(params.target), "updated_at": changed},
                    changed,
                    None,
                    type(self).__name__,
                )
                await box.run(
                    ApplyEventPeriodsAction,
                    ApplyEventPeriodsParams(
                        organization=params.organization, changed_at=changed,
                        selections=review.selections, candidate=review.candidate,
                    ),
                    {REGISTRY: store},
                )
                if staged:
                    await store.open_reference_gate(cast(str, confirmed.schema_name), staged.selected)
            control.committed = True
            sender.switched(proof)
            return HandoverResult(switched=True)
        finally:
            if not control.committed:
                if staged and staged.previous:
                    async with store.transaction():
                        await store.deployment_guard(organization=key)
                        await store.lock_reference_gate(params.organization, params.installation)
                        await box.run(StageReferenceTransferAction, plan.model_copy(update={"rollback": staged}), resources)
                sender.resume(proof)
            if transfer and transfer.finish:
                await transfer.finish(control.committed)
