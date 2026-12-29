"""Serialize one generation and record the exact decision in the owner's transaction."""

from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references.actions.check_reference_access_action import (
    CheckReferenceAccessAction,
    ReferenceAccessParams,
)
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import (
    ProtectedReferenceCoreEntity,
    ProtectedReferenceLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import ReferenceOwnerStorageWrapper
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import MemberRole, ServiceRole


class ApplyReferenceStepParams(BaseParams):
    step: Literal["reserve", "confirm", "release", "cancel"] = Field(description="Authorized protocol step")
    request: ReferenceSettlement | ReferenceBody = Field(description="Exact immutable attachment identity and any proof")


class ApplyReferenceStepResult(BaseResult):
    operation_id: UUID = Field(description="The addressed consumer operation")
    generation: UUID = Field(description="Exact attachment generation")
    decision: Literal["reserved", "confirmed", "released", "cancelled"] = Field(description="Original durable response")
    state: Literal["reserved", "confirmed", "released", "cancelled"] = Field(description="Current state of this attachment")


@meta(description="Apply a protected reference step or replay its durable decision", domain=ReferencesDomain)
@check_roles(MemberRole, ServiceRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Transaction of the owner route")
@connection(ReferenceBindingsController, key=BINDINGS, description="The owner's declared target actions")
@depends(CheckReferenceAccessAction, mode=UseCase.extend, description="Verify current usage permission for a reservation")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Verify the signed installation under the organization lock")
class ApplyReferenceStepAction(BaseAction[ApplyReferenceStepParams, ApplyReferenceStepResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the original signed request and the final evidence for the exact step")
    @context_requires("user.reference_scope", "user.reference_input")
    async def authority_aspect(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        purpose: str = params.step
        if isinstance(request, ReferenceRepairProof) and params.step == "cancel":
            request = ReferenceSettlement.model_validate(request.model_dump(include=set(ReferenceSettlement.model_fields)))
            purpose = "repair"
        if (
            not isinstance(scope, VerifiedReferenceScope) or scope.purpose != purpose
            or scope.consumer_organization_plugin_id is None or not isinstance(request, ReferenceBody)
            or request.model_dump() != params.request.model_dump()
        ):
            raise ReferenceRefusalError("not_found", 404)
        evidence = {"confirm": "saved", "cancel": "cancelled", "release": "removed"}
        if params.step == "reserve":
            if isinstance(request, ReferenceSettlement) or scope.user_id is None:
                raise ReferenceRefusalError("not_found", 404)
        elif not isinstance(request, ReferenceSettlement) or request.outcome != evidence[params.step]:
            raise ReferenceRefusalError("reference_operation_conflict", 409)
        return {"scope": scope}

    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Enter the current installation and let the owner lock its publication before any generation")
    async def admission_aspect(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        admission = await store.reference_admission(scope.organization_id, scope.owner_organization_plugin_id)
        if admission is None or admission.state.current_state != "open":
            raise ReferenceRefusalError("reference_unavailable", 409)
        await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
            organization_id=scope.organization_id, installation_id=scope.owner_organization_plugin_id,
        ), {WRITE: store})
        if params.step == "reserve":
            await box.run(CheckReferenceAccessAction, ReferenceAccessParams(
                organization_id=scope.organization_id, target_type=params.request.target.type,
                target_key=params.request.target.key, purpose="use",
            ), connections)
        return {"scope": scope}

    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @result_instance("decisions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("holds", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("live", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Lock the generation even on first cancellation, then the target and any protection, before rereading decisions")
    async def locks_aspect(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        body = params.request
        org, owner = scope.organization_id, scope.owner_organization_plugin_id
        consumer = cast(UUID, scope.consumer_organization_plugin_id)
        await store.lock_reference_generation(org, owner, consumer, body.generation)
        target = await store.reference_target(org, owner, body.target.lifetime, True)
        hold = await store.reference_protection(org, consumer, body.generation)
        rows = await store.reference_decisions(org, owner, consumer, body.generation)
        decisions = {record.reference_step.code: record for record in rows}
        if len(decisions) != len(rows):
            raise ReferenceRefusalError("reference_operation_conflict", 409)
        if target is None or target.target_type != body.target.type or target.target_key != body.target.key:
            if decisions or hold:
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope, "decisions": decisions, "holds": (hold,) if hold else (), "live": target.closed_at is None}

    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @result_instance("decisions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("holds", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("live", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reject any divergent replay and match the proof to the exact source, slot and original reservation")
    async def identity_aspect(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        body = params.request
        origin = body.originating_operation_id if isinstance(body, ReferenceSettlement) else body.operation_id
        records = cast(dict[str, ReferenceDecisionCoreEntity], state["decisions"])
        previous = records.get(params.step)
        if previous and (previous.reference_operation_id != body.operation_id or previous.request_fingerprint != body.fingerprint()):
            raise ReferenceRefusalError("reference_operation_conflict", 409)
        reservation = records.get("reserve")
        holds = cast(tuple[ProtectedReferenceCoreEntity, ...], state["holds"])
        if holds:
            hold = holds[0]
            source = (hold.reference_source_id, hold.source_type, hold.source_key)
            slot_identity = (hold.reference_slot_id, hold.slot_key, hold.relation)
            if (
                hold.reference_target.id != body.target.lifetime or hold.reference_operation_id != origin
                or source != (body.source.lifetime, body.source.type, body.source.key)
                or slot_identity != (body.slot.id, body.slot.key, body.relation) or not reservation
            ):
                raise ReferenceRefusalError("reference_operation_conflict", 409)
        if reservation:
            slot = body.slot
            if params.step == "release":
                if slot.version < 1:
                    raise ReferenceRefusalError("reference_operation_conflict", 409)
                slot = slot.model_copy(update={"version": slot.version - 1})
            original = ReferenceBody(
                operation_id=origin, generation=body.generation, source=body.source, target=body.target,
                relation=body.relation, slot=slot,
            )
            if reservation.reference_operation_id != origin or reservation.request_fingerprint != original.fingerprint():
                raise ReferenceRefusalError("reference_operation_conflict", 409)
        elif params.step == "reserve" and "cancel" in records:
            cancellation = ReferenceSettlement(
                **body.model_dump(), originating_operation_id=origin, outcome="cancelled", resulting_slot_version=None,
            )
            if records["cancel"].request_fingerprint != cancellation.fingerprint():
                raise ReferenceRefusalError("reference_operation_conflict", 409)
        return {"scope": state["scope"], "decisions": records, "holds": holds, "live": state["live"]}

    @result_instance("outcome", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("current", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @result_instance("record", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("moment", datetime, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Protect a new lifetime once and preserve terminal cancellation and release")
    async def transition_aspect(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        scope = cast(VerifiedReferenceScope, state["scope"])
        records = cast(dict[str, ReferenceDecisionCoreEntity], state["decisions"])
        holds = cast(tuple[ProtectedReferenceCoreEntity, ...], state["holds"])
        body = params.request
        moment = datetime.now(UTC)
        prior = records.get(params.step)
        current = holds[0].state.current_state if holds else "cancelled" if "cancel" in records else ""
        if prior:
            if not current:
                raise ReferenceRefusalError("reference_operation_conflict", 409)
        elif params.step == "reserve":
            if not current:
                if not state["live"]:
                    raise ReferenceRefusalError("not_found", 404)
                current = "reserved"
                await store.add_reference_protection(ProtectedReferenceCoreEntity(
                    id=uuid4(), organization_id=scope.organization_id, reference_target=AssociationOne(id=body.target.lifetime),
                    consumer_organization_plugin_id=cast(UUID, scope.consumer_organization_plugin_id), reference_source_id=body.source.lifetime,
                    reference_slot_id=body.slot.id, reference_attachment_id=body.generation, reference_operation_id=body.operation_id,
                    state=ProtectedReferenceLifecycle(current), source_type=body.source.type, source_key=body.source.key,
                    relation=body.relation, slot_key=body.slot.key, created_at=moment, updated_at=None,
                ))
        elif not holds:
            if params.step != "cancel":
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            current = "cancelled"
        elif not (params.step == "confirm" and current == "released"):
            next_state = {"cancel": "cancelled", "release": "released", "confirm": "confirmed"}[params.step]
            hold = holds[0]
            if not hold.state.can_transition(next_state):
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            updated = hold.model_copy(update={"state": hold.state.transition(next_state), "updated_at": moment})
            await store.update_reference_protection(updated)
            current = next_state
        return {
            "scope": scope, "outcome": prior.reference_outcome.code if prior else current,
            "current": current, "record": prior is None, "moment": moment,
        }

    @summary_aspect("Keep the original decision and report the current state without recovering any lost authority")
    async def decision_summary(self, params: ApplyReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections) -> ApplyReferenceStepResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        body = params.request
        result = ApplyReferenceStepResult.model_validate({
            "operation_id": body.operation_id, "generation": body.generation,
            "decision": state["outcome"], "state": state["current"],
        })
        if state["record"]:
            store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
            step = ReferenceStepEnumEntity.by_code(params.step)
            outcome = ReferenceOutcomeEnumEntity.by_code(result.decision)
            await store.add_reference_decision(ReferenceDecisionCoreEntity(
                id=uuid4(), organization_id=scope.organization_id, owner_organization_plugin_id=scope.owner_organization_plugin_id,
                consumer_organization_plugin_id=cast(UUID, scope.consumer_organization_plugin_id), reference_operation_id=body.operation_id,
                reference_attachment_id=body.generation, reference_step=AssociationOne(id=step.code, entity=step),
                reference_outcome=AssociationOne(id=outcome.code, entity=outcome), request_fingerprint=body.fingerprint(),
                created_at=cast(datetime, state["moment"]), updated_at=None,
            ))
        return result
