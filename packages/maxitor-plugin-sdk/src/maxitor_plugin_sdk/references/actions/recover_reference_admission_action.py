"""Verify the selected copy against its authoritative checkpoint and held peers."""

from dataclasses import replace
from typing import Any, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


class RecoverReferenceAdmissionParams(BaseParams):
    selected: ReferenceParticipant = Field(description="Fresh guarded selection with the new authority period")
    operation_id: UUID = Field(description="Recovery that holds the affected participants")
    epoch: int = Field(ge=1, description="Epoch issued when quarantining the restored copy")
    previous: ReferenceInventory | None = Field(description="Verified checkpoint from outside the restored copy")
    current: ReferenceInventory = Field(description="Isolated read of the restored version")
    required: tuple[tuple[ReferenceParticipant, int], ...] = Field(description="Affected peers and their exact held epochs")
    peers: tuple[ReferenceInventory, ...] = Field(description="Held evidence returned by those peers")


class RecoverReferenceAdmissionResult(BaseResult):
    verified: bool = Field(description="The installer may recheck the epoch and selection before opening")
    reason: str = Field(description="Safe reason for continued quarantine")


@meta(description="Reconcile an isolated restoration before opening any affected writer", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
class RecoverReferenceAdmissionAction(BaseAction[RecoverReferenceAdmissionParams, RecoverReferenceAdmissionResult]):
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require complete local history, the new selection, and the exact quarantine epoch")
    async def checkpoint_aspect(
        self, params: RecoverReferenceAdmissionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        previous, current = params.previous, params.current
        if current.participant != params.selected or current.epoch != params.epoch or current.operation_id != params.operation_id:
            return {"reason": "reference_stale"}
        if not previous or not previous.history or current.epoch <= previous.epoch:
            return {"reason": "reference_checkpoint_mismatch"}
        restored = replace(previous.participant, period=params.selected.period)
        if replace(previous, participant=restored, epoch=params.epoch, operation_id=params.operation_id) != current:
            return {"reason": "reference_checkpoint_mismatch"}
        return {"reason": ""}

    @summary_aspect("Prove every saved link and every outstanding protection from both installations")
    async def peers_summary(
        self, params: RecoverReferenceAdmissionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> RecoverReferenceAdmissionResult:
        reason = cast(str, state["reason"])
        local = params.selected.installation_id
        required = {p.installation_id: (p, epoch) for p, epoch in params.required}
        peers = {p.participant.installation_id: p for p in params.peers}
        if (
            (len(required), len(peers)) != (len(params.required), len(params.peers)) or local in required
            or required.keys() != peers.keys() or any(
                not peer.history or (
                    peer.participant.organization_id, peer.operation_id, peer.participant, peer.epoch
                ) != (params.selected.organization_id, params.operation_id, *required[identity])
                for identity, peer in peers.items()
            )
        ):
            return RecoverReferenceAdmissionResult(verified=False, reason="reference_peer_unverified")
        links = {link for p in (*params.peers, params.current) for link in p.attachments if local in (link.owner, link.consumer)}
        unfinished = {link for p in (*params.peers, params.current) for link in p.pending_links if local in (link.owner, link.consumer)}
        protections = {link for p in (*params.peers, params.current) for link in p.protections if local in (link.owner, link.consumer)}
        if not links.issubset(protections) or not protections.issubset(links | unfinished):
            reason = "reference_inconsistent"
        return RecoverReferenceAdmissionResult(verified=not reason, reason=reason)
