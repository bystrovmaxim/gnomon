"""Common contract for a plugin's isolated inventory of current business objects."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model import BaseParams, BaseResult
from maxitor_plugin_sdk.references.reference_object import Identifier, ObjectKey
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.reference_slot_import import ReferenceSlotImport


class ReferenceDomainInventoryParams(BaseParams):
    participant: ReferenceParticipant = Field(description="Installation bound to this backend")
    operation_id: UUID = Field(description="Maintenance operation retaining local admission")
    epoch: int = Field(ge=1, description="Current held epoch")


class ReferenceDomainInventoryResult(BaseResult):
    scope: ReferenceDomainInventoryParams = Field(description="Scope verified under the admission gate")
    targets: tuple[tuple[Identifier, ObjectKey], ...] = Field(default=(), description="Published targets only")
    slots: tuple[ReferenceSlotImport, ...] = Field(default=(), description="Existing links, reconstructed from authoritative domain rows")
