"""Confirm outgoing work and validate all incoming events before activation."""

from __future__ import annotations

from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.actions.review_handover_action import ReviewHandoverAction, ReviewHandoverParams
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
@depends(ReviewHandoverAction, mode=UseCase.extend, description="Check the replacement before the pause and under the final lock")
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

    @result_instance("parties", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("updated", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("review", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("done", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Capture the exact release, wheel and period required of each isolated backend")
    async def participants_aspect(
        self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        parties = []
        if state["transition"]:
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
        return {
            "parties": tuple(parties), "updated": state["updated"], "review": state["review"],
            "done": state["done"], "blocked": state["blocked"],
        }

    # The sender must stay paused through both transactions, the isolated verification and all rollback paths.
    @summary_aspect("Drain outside the intake locks and keep the pause until commit or rollback")
    # pylint: disable-next=too-many-statements,too-many-branches
    async def switch_summary(
        self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> HandoverResult:
        if state["done"]:
            return HandoverResult(switched=True)
        if state["blocked"]:
            return HandoverResult(switched=False, blocked=cast(dict[str, int], state["blocked"]))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        sender = control.control
        transfer = control.references if state["parties"] else None
        key = str(params.organization)
        before_roles: tuple[Literal["owner", "consumer"], ...] = ()
        after_roles: tuple[Literal["owner", "consumer"], ...] = ()
        old_gate = new_gate = None
        staged = False
        proof = await sender.pause(str(params.organization), str(uuid4()), control.timeout)
        try:
            if transfer:
                previous, selected = cast(tuple[ReferenceParticipant | None, ReferenceParticipant], state["parties"])
                before_roles, after_roles = previous.roles if previous else (), selected.roles
                if not before_roles and (
                    not transfer.drain_legacy or not transfer.still_drained or not transfer.finish or not await transfer.drain_legacy()
                ):
                    raise ValueError("legacy reference writers not drained")
                async with store.transaction():
                    await store.deployment_guard(organization=key)
                    await store.lock_reference_gate(params.organization, params.installation)
                    current = await store.handover_installation(params.organization, params.installation)
                    if current.plugin_version_id != str(params.source) or str(current.updated_at) != state["updated"]:
                        raise ValueError("stale installation before staging")
                    source = await store.handover_version(params.source, current.plugin_id, lock=True)
                    target = await store.handover_version(params.target, current.plugin_id, lock=True)
                    if not source.schema_name or not target.schema_name or target.sha256 != params.digest or (
                        previous and source.sha256 != previous.digest
                    ):
                        raise ValueError("unverified reference transfer")
                    if before_roles:
                        gates = await store.reference_gates(source.schema_name, params.organization)
                        if len(gates) != 1 or gates[0].organization_plugin_id != params.installation or gates[0].state.current_state != "open":
                            raise ValueError("stale reference admission")
                        await store.close_reference_gate(source.schema_name, gates[0], transfer.operation_id)
                        (old_gate,) = await store.reference_gates(source.schema_name, params.organization)
                    await store.transfer_references(
                        params.organization, params.installation, transfer.operation_id, source, target, before_roles, after_roles,
                    )
                    (new_gate,) = await store.reference_gates(target.schema_name, params.organization)
                staged = True
                old_scope = ReferenceDomainInventoryParams(
                    participant=previous, operation_id=transfer.operation_id, epoch=old_gate.admission_epoch,
                ) if old_gate and previous else None
                new_scope = ReferenceDomainInventoryParams(
                    participant=selected, operation_id=transfer.operation_id, epoch=new_gate.admission_epoch,
                )
                await control.verify_stage(params, old_scope, new_scope)
            async with store.transaction():
                await store.deployment_guard(organization=key)
                if transfer:
                    await store.lock_reference_gate(params.organization, params.installation)
                changed = await store.organization_lock(key)
                control.authorize(params)
                current = await store.handover_installation(params.organization, params.installation)
                if (
                    current.plugin_version_id != str(params.source)
                    or str(current.updated_at) != state["updated"]
                    or not await sender.valid(proof)
                ):
                    raise ValueError("stale installation or writer confirmation")
                source = await store.handover_version(params.source, current.plugin_id, lock=True)
                target = await store.handover_version(params.target, current.plugin_id, lock=True)
                if target.sha256 != params.digest or not target.plugin.entity:
                    raise ValueError("stale target")
                plugin = target.plugin.entity.passport_id
                grant = await control.approval(params) if plugin == JOURNAL_ID else None
                proposal = ReviewHandoverParams(
                    organization=params.organization, installation=current.id, version=target.id, generation=grant,
                    peer_approval=None if plugin == JOURNAL_ID else await control.peer_approval(params),
                )
                decision = await box.run(
                    ReviewHandoverAction, proposal, {REGISTRY: store, INTAKE: connections[INTAKE]},
                )
                review, pending = decision.review, decision.pending
                if pending.blocked:
                    return HandoverResult(switched=False, blocked=pending.blocked)
                if (params, grant, review.effects, pending.evidence) != state["review"]:
                    raise ValueError("stale handover effects")
                if transfer:
                    if not new_gate or not target.schema_name or not source.schema_name:
                        raise ValueError("missing reference gate")
                    if old_gate and await store.reference_gates(source.schema_name, params.organization) != (old_gate,):
                        raise ValueError("stale reference source gate")
                    await store.transfer_references(
                        params.organization, params.installation, transfer.operation_id, source, target,
                        before_roles, after_roles, verify_only=True,
                    )
                else:
                    await store.copy_organization(params.organization, source, target)
                control.authorize(params)
                if not await sender.valid(proof):
                    raise ValueError("writer restarted during copy")
                await store.update(
                    "organization_plugin",
                    {"organization_id": key, "id": current.id},
                    {"plugin_version_id": target.id, "updated_at": changed},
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
                if transfer and new_gate and target.schema_name:
                    await store.open_reference_gate(target.schema_name, new_gate)
            control.committed = True
            sender.switched(proof)
            return HandoverResult(switched=True)
        finally:
            if not control.committed:
                if staged and transfer and old_gate and new_gate:
                    async with store.transaction():
                        await store.deployment_guard(organization=key)
                        await store.lock_reference_gate(params.organization, params.installation)
                        current = await store.handover_installation(params.organization, params.installation)
                        source = await store.handover_version(params.source, current.plugin_id, lock=True)
                        target = await store.handover_version(params.target, current.plugin_id, lock=True)
                        if (
                            current.plugin_version_id != str(params.source) or str(current.updated_at) != state["updated"]
                            or not target.schema_name or not source.schema_name
                            or await store.reference_gates(target.schema_name, params.organization) != (new_gate,)
                        ):
                            raise ValueError("unverified rollback isolation")
                        await store.open_reference_gate(source.schema_name, old_gate)
                sender.resume(proof)
            if transfer and transfer.finish:
                await transfer.finish(control.committed)
