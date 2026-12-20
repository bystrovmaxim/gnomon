"""Open a saved lifetime in an authorized owner panel."""

import re
from typing import Any, cast
from uuid import UUID

from pydantic import Field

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
from maxitor_plugin_sdk.references.reference_panel import ReferencePanel
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import MemberRole


class OpenReferenceTargetParams(ReferenceTargetRequest, BaseParams):
    lifetime: UUID = Field(description="The lifetime retained with the saved attachment")


class OpenReferenceTargetResult(BaseResult):
    panel: ReferencePanel = Field(description="Registered owner-relative destination")


@meta(description="Open a saved target in its registered owner panel", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Plugin-local database")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared access bindings")
@depends(CheckReferenceAccessAction, mode=UseCase.include, description="Verify current target read permission")
class OpenReferenceTargetAction(BaseAction[OpenReferenceTargetParams, OpenReferenceTargetResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the exact selection to its member's verified request")
    @context_requires("user.reference_scope", "user.reference_input")
    async def selection_aspect(self, params: OpenReferenceTargetParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if (
            not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "open"
            or not isinstance(request, ReferenceTargetRequest) or request.model_dump() != params.model_dump()

        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope}

    @summary_aspect("Pin the exact lifetime and allow only the registered panel template")
    async def target_summary(self, params: OpenReferenceTargetParams, state: BaseState, box: ToolsBox, connections: Connections) -> OpenReferenceTargetResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        await store.begin()
        try:
            admission = await store.reference_admission(scope.organization_id, scope.owner_organization_plugin_id)
            if admission is None or admission.state.current_state != "open":
                raise ReferenceRefusalError("not_found", 404)
            access = await box.run(CheckReferenceAccessAction, ReferenceAccessParams(
                organization_id=scope.organization_id, target_type=params.type, target_key=params.key, purpose="open"
            ), connections)
            rows = await store.reference_targets(scope.organization_id, scope.owner_organization_plugin_id, params.type, (params.key,))
            if len(rows) != 1 or rows[0].id != params.lifetime:
                raise ReferenceRefusalError("not_found", 404)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        if access.panel:
            parts = access.panel.path.split("/")
            for template in bindings.panels:
                pattern = template.split("/")
                if len(parts) == len(pattern) and all(
                    actual == expected or re.fullmatch(r"\{[a-z][a-z0-9_]*\}", expected)
                    for actual, expected in zip(parts, pattern, strict=True)
                ):
                    return OpenReferenceTargetResult(panel=access.panel)
        raise ReferenceRefusalError("not_found", 404)
