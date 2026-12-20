"""Read a recorded step scoped to both verified installations."""

from typing import Any, cast
from uuid import UUID

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.actions.apply_reference_step_action import ApplyReferenceStepResult
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_status_request import ReferenceStatusRequest
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import ServiceRole


class ReferenceStatusParams(ReferenceStatusRequest, BaseParams):
    """Operation and generation inside a delegated consumer request."""


class ReferenceStatusResult(ApplyReferenceStepResult):
    """The original decision and the current protection state."""


@meta(description="Check a durable reference decision for its own consumer", domain=ReferencesDomain)
@check_roles(ServiceRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Local owner decisions")
class ReferenceStatusAction(BaseAction[ReferenceStatusParams, ReferenceStatusResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the step, operation and generation to the authorized status request")
    @context_requires("user.reference_scope", "user.reference_input")
    async def scope_aspect(self, params: ReferenceStatusParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if (
            not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "status"
            or scope.consumer_organization_plugin_id is None or not isinstance(request, ReferenceStatusRequest)
            or params.model_dump() != request.model_dump()
        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope}

    @summary_aspect("Never infer cancellation from a missing response")
    async def status_summary(self, params: ReferenceStatusParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceStatusResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        org, owner = scope.organization_id, scope.owner_organization_plugin_id
        consumer = cast(UUID, scope.consumer_organization_plugin_id)
        await store.begin()
        try:
            await store.lock_reference_generation(org, owner, consumer, params.generation)
            records = await store.reference_decisions(org, owner, consumer, params.generation)
            matches = [
                row for row in records if row.reference_operation_id == params.operation_id and row.reference_step.code == params.step
            ]
            if len(matches) != 1:
                raise ReferenceRefusalError("not_found", 404)
            hold = await store.reference_protection(org, consumer, params.generation)
            if hold is None and not any(row.reference_step.code == "cancel" for row in records):
                raise ReferenceRefusalError("not_found", 404)
            result = ReferenceStatusResult.model_validate({
                "operation_id": params.operation_id, "generation": params.generation,
                "decision": matches[0].reference_outcome.code, "state": hold.state.current_state if hold else "cancelled",
            })
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return result
