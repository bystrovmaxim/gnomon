"""A private capability for one writer and approved installation change."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import TYPE_CHECKING
from uuid import UUID

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.plugins.peer_approval import PeerApproval
from maxitor.core.plugins.reference_transfer import ReferenceTransfer
from maxitor_plugin_sdk.events.writer_handover import WriterHandover
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

if TYPE_CHECKING:
    from maxitor.core.plugins.actions.controlled_handover_action import HandoverParams


@meta(description="Private installer capability for one controlled installation and live sender")
class HandoverController(BaseController):
    """Only the controlled host constructs a capability. No public pause or switch endpoint."""

    def __init__(
        self,
        scope: HandoverParams,
        owner: str,
        control: WriterHandover,
        timeout: float,
        renewal: Callable[[HandoverParams], Awaitable[OrganizationJournalGrantCoreEntity | None]] | None = None,
        *,
        current_approval: Callable[[str], Awaitable[OrganizationJournalGrantCoreEntity | None]] | None = None,
        references: ReferenceTransfer | None = None,
    ) -> None:
        if control.sender.owner != owner or timeout <= 0:
            raise ValueError("invalid sender control")
        self.scope = scope.model_copy()
        self.owner = owner
        self.control = control
        self.generation = control.sender.generation
        self.timeout = timeout
        self.renewal = renewal
        self.current_approval = current_approval
        self.references = references
        self.committed = False

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    async def approval(self, params: HandoverParams) -> UUID | None:
        """The host checks renewal under the lock. The installer cannot write grants."""
        self.authorize(params)
        row = await self.renewal(params) if self.renewal else None
        if not row or row.ended_at is not None:
            return None
        if (
            row.organization_id == params.organization
            and str(row.organization_plugin.id) == str(params.installation)
            and str(row.plugin_version.id) == str(params.target)
            and row.wheel_digest == params.digest
        ):
            return row.generation
        return None

    async def peer_approval(self, params: HandoverParams) -> PeerApproval | None:
        """Read the current grant through the core without giving the installer grant access."""
        self.authorize(params)
        row = await self.current_approval(str(params.organization)) if self.current_approval else None
        if (
            not row or row.ended_at is not None or row.organization_id != params.organization
            or str(row.organization_plugin.id) == str(params.installation)
        ):
            return None
        return PeerApproval(
            organization=str(row.organization_id), installation=str(row.organization_plugin.id),
            version=str(row.plugin_version.id), digest=row.wheel_digest, generation=row.generation,
        )

    def authorize(self, params: HandoverParams) -> None:
        if (
            self.scope != params
            or self.owner != self.control.sender.owner
            or self.generation != self.control.sender.generation
            or params.source == params.target
        ):
            raise ValueError("stale handover capability")

    async def verify_stage(
        self, params: HandoverParams, prior: ReferenceDomainInventoryParams | None, target: ReferenceDomainInventoryParams,
    ) -> None:
        """Validate the private host's reply against both exact bindings before entering the final transaction."""
        self.authorize(params)
        if not self.references or self.references.operation_id != target.operation_id:
            raise ValueError("stale reference transfer")
        previous, copied = await self.references.stage(prior, target)
        if (
            copied.participant != target.participant or copied.epoch != target.epoch or not copied.history
            or copied.operation_id != target.operation_id or (previous is None) != (prior is None)
        ):
            raise ValueError("reference inventory mismatch")
        if prior and previous:
            if (
                previous.participant != prior.participant or previous.epoch != prior.epoch
                or previous.operation_id != target.operation_id or not previous.history
            ):
                raise ValueError("reference source mismatch")
            if prior.participant.roles == target.participant.roles and replace(
                previous, participant=copied.participant, epoch=copied.epoch,
            ) != copied:
                raise ValueError("reference transfer mismatch")
        elif not self.references.still_drained or not await self.references.still_drained():
            raise ValueError("legacy reference fence lost")
