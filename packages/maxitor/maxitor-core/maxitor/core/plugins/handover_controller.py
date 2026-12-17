"""A private capability for one writer and approved installation change."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING
from uuid import UUID

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor_plugin_sdk.events.writer_handover import WriterHandover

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
    ) -> None:
        if control.sender.owner != owner or timeout <= 0:
            raise ValueError("invalid sender control")
        self.scope = scope.model_copy()
        self.owner = owner
        self.control = control
        self.generation = control.sender.generation
        self.timeout = timeout
        self.renewal = renewal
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

    def authorize(self, params: HandoverParams) -> None:
        if (
            self.scope != params
            or self.owner != self.control.sender.owner
            or self.generation != self.control.sender.generation
            or params.source == params.target
        ):
            raise ValueError("stale handover capability")
