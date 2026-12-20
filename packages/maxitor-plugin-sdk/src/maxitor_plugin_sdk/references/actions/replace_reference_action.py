"""Replace a saved attachment without opening a gap in protection."""

from typing import Any, cast
from uuid import UUID

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.actions.authorize_reference_action import (
    AuthorizeReferenceAction,
    AuthorizeReferenceParams,
)
from maxitor_plugin_sdk.references.actions.cancel_reference_attempt_action import (
    CancelReferenceAttemptAction,
    CancelReferenceAttemptParams,
)
from maxitor_plugin_sdk.references.actions.stage_reference_action import StageReferenceAction, StageReferenceParams
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_change import ReferenceChange
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_selection import ReferenceSelection
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import MemberRole


class ReplaceReferenceParams(ReferenceSelection, BaseParams):
    """One immutable replace request."""


class ReplaceReferenceResult(ReferenceChange, BaseResult):
    """Local outcome independent of the owner's confirmation reply."""


@meta(description="Protect the new generation before retiring a previous attachment", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Consumer domain and SDK transaction")
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Authorized owner transport")
@connection(ReferenceBindingsController, key=BINDINGS, description="Domain bindings")
@depends(AuthorizeReferenceAction, mode=UseCase.include, description="Resolve and reserve for the initiating member")
@depends(StageReferenceAction, mode=UseCase.include, description="Durable intent and atomic local switch")
@depends(CancelReferenceAttemptAction, mode=UseCase.extend, description="Recover the actual outcome or cancel before replying")
class ReplaceReferenceAction(BaseAction[ReplaceReferenceParams, ReplaceReferenceResult]):
    @result_instance("provider", ReferenceProvider, required=True)  # type: ignore[untyped-decorator]
    @result_instance("proposal", ReferenceChange, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Commit an immutable replace intent before the first reservation attempt")
    async def intent_aspect(self, params: ReplaceReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        identified = await box.run(AuthorizeReferenceAction, AuthorizeReferenceParams(edit=params), {
            REFERENCE_GATEWAY: connections[REFERENCE_GATEWAY], BINDINGS: connections[BINDINGS],
        })
        await store.begin()
        try:
            intent = await box.run(StageReferenceAction, StageReferenceParams(
                edit=params, provider=identified.provider, action="replace",
            ), {CONSUMER: store, BINDINGS: connections[BINDINGS]})
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {"provider": identified.provider, "proposal": intent.change}

    @summary_aspect("Reserve outside the local transaction and commit the final replace with its settlement steps")
    async def save_summary(self, params: ReplaceReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReplaceReferenceResult:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        proposal = cast(ReferenceChange, state["proposal"])
        provider = cast(ReferenceProvider, state["provider"])
        if proposal.outcome != "pending":
            return ReplaceReferenceResult.model_validate(proposal.model_dump())
        try:
            await box.run(AuthorizeReferenceAction, AuthorizeReferenceParams(
                edit=params, provider=provider, generation=proposal.generation,
            ), {REFERENCE_GATEWAY: connections[REFERENCE_GATEWAY], BINDINGS: connections[BINDINGS]})
            await store.begin()
            try:
                saved = await box.run(StageReferenceAction, StageReferenceParams(
                    edit=params, provider=provider, action="replace", reserved=proposal.generation,
                ), {CONSUMER: store, BINDINGS: connections[BINDINGS]})
                await store.commit()
            except BaseException:
                await store.rollback()
                raise
            return ReplaceReferenceResult.model_validate(saved.change.model_dump())
        except (ReferenceRefusalError, HandleError, ValueError, RuntimeError) as failure:
            try:
                await store.begin()
                try:
                    final = await box.run(CancelReferenceAttemptAction, CancelReferenceAttemptParams(
                        organization_id=provider.organization_id, consumer_organization_plugin_id=provider.consumer_organization_plugin_id,
                        operation_id=proposal.operation_id, generation=cast(UUID, proposal.generation),
                    ), {CONSUMER: store})
                    await store.commit()
                except BaseException:
                    await store.rollback()
                    raise
            except (ReferenceRefusalError, HandleError):
                return ReplaceReferenceResult.model_validate(proposal.model_dump())
            if final.change.outcome == "saved":
                return ReplaceReferenceResult.model_validate(final.change.model_dump())
            raise failure
