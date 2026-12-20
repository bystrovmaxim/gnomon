"""Expose the maintenance resource on the transaction selected by its host."""

from typing import TYPE_CHECKING, cast
from uuid import UUID

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import (
    OWNER_ENTITIES,
    ReferenceOwnerStorageWrapper,
)

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import ReferenceMaintenanceStorage

MAINTENANCE_ENTITIES = (*OWNER_ENTITIES, ReferenceSourceCoreEntity, ReferenceSlotCoreEntity,
                        ReferenceAttachmentCoreEntity, ReferenceOperationCoreEntity, ReferenceStepCoreEntity)


@meta(description="Read held evidence and backfill existing identities on the maintenance transaction")
@entities(*MAINTENANCE_ENTITIES)
class ReferenceMaintenanceStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["ReferenceMaintenanceStorageWrapper"]:
        return cls

    reference_admission = ReferenceOwnerStorageWrapper.reference_admission
    create_reference_target = ReferenceOwnerStorageWrapper.create_reference_target
    add_reference_protection = ReferenceOwnerStorageWrapper.add_reference_protection
    add_reference_decision = ReferenceOwnerStorageWrapper.add_reference_decision

    async def lock_inventory(self, organization: UUID, installation: UUID) -> None:
        await cast("ReferenceMaintenanceStorage", self._connection_manager).lock_inventory(organization, installation)

    async def held_records(self, organization: UUID) -> tuple[BaseCoreEntity, ...]:
        return await cast("ReferenceMaintenanceStorage", self._connection_manager).held_records(organization)

    async def hold(self, organization: UUID, installation: UUID, epoch: int, operation: UUID) -> ReferenceAdmissionCoreEntity:
        return await cast("ReferenceMaintenanceStorage", self._connection_manager).hold(organization, installation, epoch, operation)

    async def import_slot(
        self, source: ReferenceSourceCoreEntity, slot: ReferenceSlotCoreEntity,
        attachment: ReferenceAttachmentCoreEntity, operation: ReferenceOperationCoreEntity,
    ) -> None:
        await cast("ReferenceMaintenanceStorage", self._connection_manager).import_slot(source, slot, attachment, operation)
