"""A private host binding for one reviewed same-plugin transfer."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory


@dataclass(frozen=True)
class ReferenceTransfer:
    operation_id: UUID
    stage: Callable[
        [ReferenceDomainInventoryParams | None, ReferenceDomainInventoryParams],
        Awaitable[tuple[ReferenceInventory | None, ReferenceInventory]],
    ]
    drain_legacy: Callable[[], Awaitable[bool]] | None = None
    still_drained: Callable[[], Awaitable[bool]] | None = None
    finish: Callable[[bool], Awaitable[None]] | None = None
