"""Apply an original cancellation and its reviewed audit under one generation lock."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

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
from maxitor_plugin_sdk.references.actions.apply_reference_step_action import (
    ApplyReferenceStepAction,
    ApplyReferenceStepParams,
)
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_intervention_result import ReferenceInterventionResult
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import ServiceRole


class RepairReferenceParams(ReferenceRepairProof, BaseParams):
    """The consumer's original settlement and the operator's signed review."""


class RepairReferenceResult(ReferenceInterventionResult, BaseResult):
    """Recorded decision, also returned on replay."""


@meta(description="Audit an exact cancellation of a reserved generation", domain=ReferencesDomain)
@check_roles(ServiceRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Serialize the cancellation with normal delivery")
@connection(ReferenceBindingsController, key=BINDINGS, description="Validated owner bindings")
@depends(ApplyReferenceStepAction, mode=UseCase.extend, description="Apply only the consumer's original cancellation")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Verify the signed installation under the organization lock")
class RepairReferenceAction(BaseAction[RepairReferenceParams, RepairReferenceResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Accept only the exact service re-delivery reviewed by the core")
    @context_requires("user.reference_scope", "user.reference_input")
    async def verify_aspect(
        self, params: RepairReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state, box, connections
        scope = ctx.get("user.reference_scope")
        data = ctx.get("user.reference_input")
        if (not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "repair"
                or not isinstance(data, ReferenceRepairProof) or data.model_dump() != params.model_dump()
                or params.expires < int(datetime.now(UTC).timestamp())):
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope}

    @summary_aspect("Recheck the reserved generation and commit the outcome and audit together")
    async def repair_summary(
        self, params: RepairReferenceParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> RepairReferenceResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        org, owner, consumer = scope.organization_id, scope.owner_organization_plugin_id, cast(UUID, scope.consumer_organization_plugin_id)
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        await store.begin()
        try:
            admission = await store.reference_admission(org, owner)
            if not admission or admission.state.current_state != "open":
                raise ReferenceRefusalError("reference_unavailable", 409)
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=org, installation_id=owner,
            ), {WRITE: store})
            await store.lock_reference_generation(org, owner, consumer, params.generation)
            previous = await store.reference_attempt(org, owner, consumer, params.attempt_id)
            if previous:
                matches = (
                    previous.actor_id, previous.reference_operation_id, previous.reference_attachment_id, previous.reason
                ) == (params.actor_id, params.operation_id, params.generation, params.reason)
                result = RepairReferenceResult(
                    outcome="repaired" if matches and previous.reference_outcome.code == "cancelled" else "refused",
                    recorded_at=previous.created_at,
                )
            else:
                target = await store.reference_target(org, owner, params.target.lifetime, True)
                hold = await store.reference_protection(org, consumer, params.generation)
                decisions = await store.reference_decisions(org, owner, consumer, params.generation)
                original = ReferenceBody.model_validate(params.model_dump(include=set(ReferenceBody.model_fields)))
                expected = (
                    target and target.closed_at is None and hold and hold.state.current_state == "reserved"
                    and hold.reference_operation_id == params.operation_id and hold.reference_target.id == params.target.lifetime
                    and any(d.reference_step.code == "reserve" and d.request_fingerprint == original.fingerprint()
                            and d.reference_outcome.code == "reserved" for d in decisions)
                )
                if expected:
                    cancellation = ReferenceSettlement.model_validate(params.model_dump(include=set(ReferenceSettlement.model_fields)))
                    await box.run(ApplyReferenceStepAction, ApplyReferenceStepParams(step="cancel", request=cancellation), connections)
                moment = datetime.now(UTC)
                outcome = ReferenceOutcomeEnumEntity.by_code("cancelled" if expected else "refused")
                reason = ReferenceReasonEnumEntity.by_code("cancelled")
                await store.record_reference_attempt(ReferenceRepairAttemptCoreEntity(
                    id=uuid4(), organization_id=org, owner_organization_plugin_id=owner, consumer_organization_plugin_id=consumer,
                    actor_id=params.actor_id, reference_operation_id=params.operation_id, reference_attachment_id=params.generation,
                    attempt_id=params.attempt_id, observed_decision="reserved", reason=params.reason,
                    reference_reason=AssociationOne(id=reason.code, entity=reason),
                    reference_outcome=AssociationOne(id=outcome.code, entity=outcome), created_at=moment, updated_at=None,
                ))
                result = RepairReferenceResult(outcome="repaired" if expected else "refused", recorded_at=moment)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return result
