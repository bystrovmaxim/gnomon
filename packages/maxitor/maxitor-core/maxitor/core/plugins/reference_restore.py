"""A private, scoped restore request. The authoritative checkpoint is kept outside the restored store."""

from dataclasses import dataclass
from uuid import UUID

from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory


@dataclass(frozen=True)
class ReferenceRestore:
    organization: UUID
    installation: UUID
    operation: UUID
    previous: ReferenceInventory | None
