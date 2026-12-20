"""Resolve a target from one opaque query value."""

from typing import Any, cast

from aoa.action_machine.context.context_view import ContextView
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
from maxitor_plugin_sdk.references.actions.check_reference_access_action import (
    CheckReferenceAccessAction,
    ReferenceAccessParams,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import MemberRole


class ResolveReferenceTargetParams(ReferenceTargetRequest, BaseParams):
    """The exact type, public key and use verified by core."""


class ResolveReferenceTargetResult(ReferenceObject, BaseResult):
    """Visible identity with no business content."""


@meta(description="Select a live target for a new attachment", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Plugin-local database")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared access bindings")
@depends(CheckReferenceAccessAction, mode=UseCase.include, description="Verify current target use permission")
class ResolveReferenceTargetAction(BaseAction[ResolveReferenceTargetParams, ResolveReferenceTargetResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the exact selection to its member's verified request")
    @context_requires("user.reference_scope", "user.reference_input")
    async def selection_aspect(self, params: ResolveReferenceTargetParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if (
            not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "resolve"
            or not isinstance(request, ReferenceTargetRequest) or request.model_dump() != params.model_dump()
            or params.lifetime is not None
        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope}

    @summary_aspect("Return only the live lifetime under current use rights")
    async def target_summary(self, params: ResolveReferenceTargetParams, state: BaseState, box: ToolsBox, connections: Connections) -> ResolveReferenceTargetResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        await store.begin()
        try:
            admission = await store.reference_admission(scope.organization_id, scope.owner_organization_plugin_id)
            if admission is None or admission.state.current_state != "open":
                raise ReferenceRefusalError("not_found", 404)
            await box.run(CheckReferenceAccessAction, ReferenceAccessParams(
                organization_id=scope.organization_id, target_type=params.type, target_key=params.key, purpose="use"
            ), connections)
            rows = await store.reference_targets(scope.organization_id, scope.owner_organization_plugin_id, params.type, (params.key,))
            if len(rows) != 1:
                raise ReferenceRefusalError("not_found", 404)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ResolveReferenceTargetResult(type=params.type, key=params.key, lifetime=rows[0].id)
