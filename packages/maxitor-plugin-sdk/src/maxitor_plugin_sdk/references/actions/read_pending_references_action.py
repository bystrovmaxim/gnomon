"""List reserved generations with no object content or source labels."""

from typing import cast

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.pending_reference import PendingReference
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import AdministratorRole


class ReadPendingReferencesParams(ReferenceOperatorRequest, BaseParams):
    """Exact owner identified by the scoped credential."""


class ReadPendingReferencesResult(BaseResult):
    records: tuple[PendingReference, ...]


@meta(description="Read up to 32 unresolved reservations on one installation", domain=ReferencesDomain)
@check_roles(AdministratorRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Read the selected owner's local protections")
class ReadPendingReferencesAction(BaseAction[ReadPendingReferencesParams, ReadPendingReferencesResult]):
    @summary_aspect("Check the operator scope before reading the local reservation index")
    @context_requires("user.reference_scope", "user.reference_input")
    async def pending_summary(
        self, params: ReadPendingReferencesParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> ReadPendingReferencesResult:
        _ = state, box
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if (not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "pending"
                or not isinstance(request, ReferenceOperatorRequest) or request.model_dump() != params.model_dump()
                or params.owner_organization_plugin_id != scope.owner_organization_plugin_id):
            raise ReferenceRefusalError("not_found", 404)
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        holds = await store.pending_references(scope.organization_id, scope.owner_organization_plugin_id)
        return ReadPendingReferencesResult(records=tuple(PendingReference(
            consumer_organization_plugin_id=hold.consumer_organization_plugin_id, operation_id=hold.reference_operation_id,
            generation=hold.reference_attachment_id, attempted_at=hold.created_at,
        ) for hold in holds))
