"""Close a source and release all current generations."""

from typing import Any, cast
from uuid import UUID

from pydantic import Field, SecretStr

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
from maxitor_plugin_sdk.references.actions.retire_reference_action import RetireReferenceAction, RetireReferenceParams
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_change import ReferenceChange
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import MemberRole


class RemoveReferenceSourceParams(BaseParams):
    operation_id: UUID = Field(description="Stable identity of the deletion")
    source: ReferenceObject = Field(description="Exact source to remove")


class RemoveReferenceSourceResult(ReferenceChange, BaseResult):
    """Local outcome without waiting for the former owner's availability."""


@meta(description="Close a source and release all current generations", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Consumer transaction")
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Local authority only")
@connection(ReferenceBindingsController, key=BINDINGS, description="Domain bindings")
@depends(RetireReferenceAction, mode=UseCase.include, description="Retire uses with the business change")
class RemoveReferenceSourceAction(BaseAction[RemoveReferenceSourceParams, RemoveReferenceSourceResult]):
    @result_instance("provider", ReferenceProvider, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require the current member's writable tab even if the owner is unavailable")
    @context_requires("user.organization", "user.credential")
    async def scope_aspect(self, params: RemoveReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        code, token = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        provider = await gateway.discover(code, token)
        await gateway.require_writable(code, token)
        return {"provider": provider}

    @summary_aspect("Commit local removal and settlement together without a remote call under lock")
    async def removal_summary(self, params: RemoveReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections) -> RemoveReferenceSourceResult:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        await store.begin()
        try:
            result = await box.run(RetireReferenceAction, RetireReferenceParams(
                provider=cast(ReferenceProvider, state["provider"]), operation_id=params.operation_id,
                source=params.source, detach=None,
            ), {CONSUMER: store, BINDINGS: connections[BINDINGS]})
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return RemoveReferenceSourceResult.model_validate(result.change.model_dump())
