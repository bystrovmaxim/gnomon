"""Read a registered panel only for the exact saved target and a currently readable source."""

from typing import Any, cast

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
from maxitor_plugin_sdk.references.actions.lock_reference_source_action import (
    LockReferenceSourceAction,
    LockReferenceSourceParams,
)
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_panel import ReferencePanel
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import MemberRole


class OpenSavedReferenceParams(BaseParams):
    source: ReferenceObject = Field(description="Exact source lifetime")
    relation: Identifier = Field(description="Declared source use")
    slot: ReferenceSlot = Field(description="Current observed slot and its version")


class OpenSavedReferenceResult(BaseResult):
    owner: Identifier = Field(description="Gateway-verified owner name")
    panel: ReferencePanel = Field(description="Registered internal panel and opaque query values")


@meta(description="Open an existing link under independent read access at both participants", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Local source")
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Current owner and delegated reader")
@connection(ReferenceBindingsController, key=BINDINGS, description="Source contracts")
@depends(LockReferenceSourceAction, mode=UseCase.include, description="Read only the currently visible source")
class OpenSavedReferenceAction(BaseAction[OpenSavedReferenceParams, OpenSavedReferenceResult]):
    @result_instance("local", ReferenceProvider, required=True)  # type: ignore[untyped-decorator]
    @result_instance("target", ReferenceAttachmentCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read the actual committed attachment under the requesting member")
    @context_requires("user.organization", "user.credential")
    async def source_aspect(self, params: OpenSavedReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        local = await gateway.discover(str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential")))
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        await store.begin()
        try:
            source = await box.run(LockReferenceSourceAction, LockReferenceSourceParams(
                organization_id=local.organization_id, consumer_organization_plugin_id=local.consumer_organization_plugin_id,
                source=params.source, relation=params.relation, slot=params.slot, purpose="read",
            ), {CONSUMER: store, BINDINGS: connections[BINDINGS]})
            target = await store.reference_attachment(local.organization_id, params.slot.id)
            if not target or source.slots[0] != params.slot:
                raise ReferenceRefusalError("not_found", 404)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {"local": local, "target": target}

    @summary_aspect("Resolve the current owner without escalating a read into an attachment")
    @context_requires("user.organization", "user.credential")
    async def panel_summary(self, params: OpenSavedReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> OpenSavedReferenceResult:
        target = cast(ReferenceAttachmentCoreEntity, state["target"])
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        if ReferenceUse(target.owner_passport_id, target.target_type, params.source.type, params.relation) not in bindings.uses:
            raise ReferenceRefusalError("not_found", 404)
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        code, bearer = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        local = cast(ReferenceProvider, state["local"])
        provider = await gateway.discover(code, bearer, target.owner_passport_id)
        if (
            not provider.owner or provider.organization_id != local.organization_id
            or provider.consumer_organization_plugin_id != local.consumer_organization_plugin_id
            or provider.owner_organization_plugin_id != target.owner_organization_plugin_id
        ):
            raise ReferenceRefusalError("not_found", 404)
        panel = await gateway.open_panel(code, bearer, provider, ReferenceTargetRequest(
            type=target.target_type, key=target.target_key, lifetime=target.reference_target_id,
            source=params.source.type, relation=params.relation,
        ))
        return OpenSavedReferenceResult(owner=provider.owner, panel=panel)
