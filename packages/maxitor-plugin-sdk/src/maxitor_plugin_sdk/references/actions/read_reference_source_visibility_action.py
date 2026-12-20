"""Check the source side of core's authenticated blocker read without a reverse dependency."""

from typing import Any, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.exceptions.access_denied import AccessDenied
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
from maxitor_plugin_sdk.references.actions.source_access_action import SourceAccessAction, SourceAccessParams
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_sources_request import ReferenceSourcesRequest
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.references.visible_reference_source import VisibleReferenceSource
from maxitor_plugin_sdk.roles import MemberRole


class ReadReferenceSourceVisibilityParams(ReferenceSourcesRequest, BaseParams):
    """Exact internal candidates for a single installation and owner lifetime."""


class ReadReferenceSourceVisibilityResult(BaseResult):
    visible: tuple[VisibleReferenceSource, ...] = Field(max_length=100, description="Display data for authorized sources only")


@meta(description="Check the reader and each candidate's current source link", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Plugin-local database")
@depends(SourceAccessAction, mode=UseCase.extend, description="Require current read access to every saved source")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared access bindings")
class ReadReferenceSourceVisibilityAction(BaseAction[ReadReferenceSourceVisibilityParams, ReadReferenceSourceVisibilityResult]):
    @result_instance("organization", UUID, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the private batch to one verified consumer, target owner and reader")
    @context_requires("user.reference_scope", "user.reference_input")
    async def scope_aspect(self, params: ReadReferenceSourceVisibilityParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "sources":
            raise ReferenceRefusalError("not_found", 404)
        if (
            not isinstance(request, ReferenceSourcesRequest) or params.model_dump() != request.model_dump()
            or params.owner_organization_plugin_id != scope.owner_organization_plugin_id
            or any(item.consumer_organization_plugin_id != scope.consumer_organization_plugin_id for item in params.candidates)
        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"organization": scope.organization_id}

    @summary_aspect("Return only exact current attachments visible to the same reader")
    async def visible_summary(self, params: ReadReferenceSourceVisibilityParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReadReferenceSourceVisibilityResult:
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        org = cast(UUID, state["organization"])
        visible = []
        await store.begin()
        try:
            admission = await store.reference_admission(org, params.candidates[0].consumer_organization_plugin_id)
            if not admission or admission.state.current_state != "open":
                raise ReferenceRefusalError("not_found", 404)
            for candidate in params.candidates:
                actual = await store.visible_reference_attachment(org, params.owner_organization_plugin_id, params.target, candidate)
                if not actual or ReferenceUse(
                    actual.owner_passport_id, params.target.type, candidate.source.type, candidate.relation
                ) not in bindings.uses:
                    continue
                try:
                    result = await box.run(SourceAccessAction, SourceAccessParams(
                        organization_id=org, source=candidate.source, purpose="read",
                    ), connections)
                except AccessDenied:
                    continue
                except ReferenceRefusalError as refusal:
                    if refusal.status in (403, 404):
                        continue
                    raise
                if result.title:
                    visible.append(VisibleReferenceSource(generation=candidate.generation, title=result.title))
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ReadReferenceSourceVisibilityResult(visible=tuple(visible))
