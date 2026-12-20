"""Expose the controlled installer operation separately from the ordinary install loop."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from maxitor.core.plugins.actions.controlled_handover_action import (
    ControlledHandoverAction,
    HandoverParams,
    HandoverResult,
)
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.reference_transfer import ReferenceTransfer
from maxitor.plugin_installer.reference_backend import ReferenceBackend
from maxitor_plugin_sdk.references.reference_domain_inventory import (
    ReferenceDomainInventoryParams,
    ReferenceDomainInventoryResult,
)
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory

__all__ = ["ControlledHandoverAction", "HandoverController", "HandoverParams", "HandoverResult", "ReferenceBackend", "reference_transfer"]


def reference_transfer(
    operation: UUID, source: ReferenceBackend | None, target: ReferenceBackend, *,
    consumers: tuple[ReferenceDomainInventoryResult, ...] = (), owners: tuple[ReferenceInventory, ...] = (),
    drain_legacy: Callable[[], Awaitable[bool]] | None = None, still_drained: Callable[[], Awaitable[bool]] | None = None,
    finish: Callable[[bool], Awaitable[None]] | None = None,
) -> ReferenceTransfer:
    """Construct the capability only from the private reviewed host bindings for this change."""
    async def stage(
        prior: ReferenceDomainInventoryParams | None, selected: ReferenceDomainInventoryParams,
    ) -> tuple[ReferenceInventory | None, ReferenceInventory]:
        if selected.operation_id != operation or (prior is None) != (source is None):
            raise ValueError("wrong maintenance operation")
        previous = await source.inspect(prior) if source and prior else None
        if not prior or prior.participant.roles != selected.participant.roles:
            await target.adopt(selected, consumers, owners)
        return previous, await target.inspect(selected)

    return ReferenceTransfer(operation, stage, drain_legacy, still_drained, finish)
