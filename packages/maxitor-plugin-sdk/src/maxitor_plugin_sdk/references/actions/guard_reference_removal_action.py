"""Check and close the requested lifetimes inside the caller's transaction."""

from base64 import urlsafe_b64encode
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import ReferenceOwnerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class GuardReferenceRemovalParams(BaseParams):
    organization_id: UUID = Field(description="Organization of the authorized domain change")
    owner_organization_plugin_id: UUID = Field(description="Installation executing the change")
    target_type: Identifier = Field(description="Declared target affected by this removal")
    targets: tuple[ReferenceObject, ...] = Field(min_length=1, description="Observed lifetimes to close together")
    changed_at: datetime = Field(description="Publication timestamp shared by the domain change")


class GuardReferenceRemovalResult(BaseResult):
    closed: tuple[UUID, ...] = Field(description="Lifetimes closed by the caller's pending transaction")


@meta(description="Keep every protected lifetime available during a domain removal", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Transaction of the removal or rollback")
class GuardReferenceRemovalAction(BaseAction[GuardReferenceRemovalParams, GuardReferenceRemovalResult]):
    @result_instance("lifetimes", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Lock all current lifetimes in a stable order and reject a missing or reused one")
    async def lifetimes_aspect(self, params: GuardReferenceRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        admission = await store.reference_admission(params.organization_id, params.owner_organization_plugin_id)
        if admission is None or admission.state.current_state != "open":
            raise ReferenceRefusalError("reference_unavailable", 409)
        current = await store.reference_targets(
            params.organization_id, params.owner_organization_plugin_id, params.target_type, tuple(t.key for t in params.targets)
        )
        expected = {(t.type, t.key, t.lifetime) for t in params.targets}
        if len(current) != len(params.targets) or expected != {(t.target_type, t.target_key, t.id) for t in current}:
            raise ReferenceRefusalError("reference_lifetime_mismatch", 409)
        return {"lifetimes": tuple(t.id for t in current)}

    @result_instance("lifetimes", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read fresh local protections under the target locks and disclose only a locator")
    async def blockers_aspect(self, params: GuardReferenceRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        lifetimes = cast(tuple[UUID, ...], state["lifetimes"])
        blocking = await store.reference_in_use(params.organization_id, lifetimes)
        if blocking is not None:
            lifetime = cast(UUID, blocking.reference_target.id)
            raw = params.organization_id.bytes + params.owner_organization_plugin_id.bytes + lifetime.bytes
            raise ReferenceRefusalError("reference_in_use", 409, urlsafe_b64encode(raw).decode("ascii"))
        return {"lifetimes": lifetimes}

    @summary_aspect("Close the verified set without committing the caller's change")
    async def close_summary(self, params: GuardReferenceRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> GuardReferenceRemovalResult:
        store = cast(ReferenceOwnerStorageWrapper, connections[OWNER])
        lifetimes = cast(tuple[UUID, ...], state["lifetimes"])
        await store.close_reference_targets(params.organization_id, params.owner_organization_plugin_id, lifetimes, params.changed_at)
        return GuardReferenceRemovalResult(closed=lifetimes)
