"""Named consumer operations on the caller's existing transaction."""

from datetime import datetime
from typing import TYPE_CHECKING, cast
from uuid import UUID

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity
from maxitor_plugin_sdk.installation_write_storage import InstallationWriteStorageWrapper
from maxitor_plugin_sdk.references.model.reference_action_enum_entity import ReferenceActionEnumEntity
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import (
    ReferenceAttachmentCoreEntity,
)
from maxitor_plugin_sdk.references.model.reference_error_enum_entity import ReferenceErrorEnumEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
)
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.reference_candidate import ReferenceCandidate
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import ReferenceOwnerStorageWrapper

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.storage.reference_consumer_storage import ReferenceConsumerStorage

CONSUMER_ENTITIES = (
    InstallationSelectionCoreEntity,
    ReferenceSourceCoreEntity,
    ReferenceSlotCoreEntity,
    ReferenceAttachmentCoreEntity,
    ReferenceOperationCoreEntity,
    ReferenceStepCoreEntity,
    ReferenceStepEnumEntity,
    ReferenceActionEnumEntity,
    ReferenceErrorEnumEntity,
    ReferenceAdmissionCoreEntity,
)


@meta(description="Local consumer operations on the caller's transaction")
@entities(*CONSUMER_ENTITIES)
class ReferenceConsumerStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["ReferenceConsumerStorageWrapper"]:
        return cls

    lock_write_selection = InstallationWriteStorageWrapper.lock_write_selection

    reference_admission = ReferenceOwnerStorageWrapper.reference_admission

    async def create_reference_source(self: SqlStorageWrapper, organization: UUID, consumer: UUID, source: ReferenceObject) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).create_reference_source(organization, consumer, source)

    async def create_reference_slot(self: SqlStorageWrapper, organization: UUID, source: UUID, relation: str, slot: ReferenceSlot) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).create_reference_slot(organization, source, relation, slot)

    async def reference_source(self: SqlStorageWrapper, organization: UUID, consumer: UUID, source: UUID, lock: bool = False) -> ReferenceSourceCoreEntity | None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).reference_source(organization, consumer, source, lock)

    async def close_reference_source(self: SqlStorageWrapper, organization: UUID, consumer: UUID, source: UUID) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).close_reference_source(organization, consumer, source)

    async def reference_slots(self: SqlStorageWrapper, organization: UUID, source: UUID, slot: UUID | None = None, lock: bool = False) -> tuple[ReferenceSlotCoreEntity, ...]:
        return await cast("ReferenceConsumerStorage", self._connection_manager).reference_slots(organization, source, slot, lock)

    async def advance_reference_slot(self: SqlStorageWrapper, organization: UUID, slot: UUID, expected: int) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).advance_reference_slot(organization, slot, expected)

    async def reference_attachment(self: SqlStorageWrapper, organization: UUID, slot: UUID, generation: UUID | None = None) -> ReferenceAttachmentCoreEntity | None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).reference_attachment(organization, slot, generation)

    async def propose_reference_attachment(self: SqlStorageWrapper, organization: UUID, slot: UUID, generation: UUID, owner: UUID, passport: str, target: ReferenceObject) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).propose_reference_attachment(organization, slot, generation, owner, passport, target)

    async def change_reference_attachment(self: SqlStorageWrapper, organization: UUID, slot: UUID, generation: UUID, prior: str, outcome: str) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).change_reference_attachment(organization, slot, generation, prior, outcome)

    async def reference_operations(self: SqlStorageWrapper, organization: UUID, operation: UUID | None = None, slot: UUID | None = None, generation: UUID | None = None, lock: bool = False) -> tuple[ReferenceOperationCoreEntity, ...]:
        return await cast("ReferenceConsumerStorage", self._connection_manager).reference_operations(organization, operation, slot, generation, lock)

    async def add_reference_operation(self: SqlStorageWrapper, record: ReferenceOperationCoreEntity) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).add_reference_operation(record)

    async def finish_reference_operation(self: SqlStorageWrapper, organization: UUID, operation: UUID, outcome: str, version: int | None) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).finish_reference_operation(organization, operation, outcome, version)

    async def add_reference_step(self: SqlStorageWrapper, organization: UUID, operation: UUID, generation: UUID, step: str) -> None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).add_reference_step(organization, operation, generation, step)

    async def reference_steps(self: SqlStorageWrapper, organization: UUID, operation: UUID, lock: bool = False) -> tuple[ReferenceStepCoreEntity, ...]:
        return await cast("ReferenceConsumerStorage", self._connection_manager).reference_steps(organization, operation, lock)

    async def recovery_selections(self: SqlStorageWrapper, organizations: tuple[UUID, ...]) -> tuple[InstallationSelectionCoreEntity, ...]:
        return await cast("ReferenceConsumerStorage", self._connection_manager).recovery_selections(organizations)

    async def due_reference_steps(self: SqlStorageWrapper, batch: int, retry: bool = False) -> tuple[ReferenceStepCoreEntity, ...]:
        return await cast("ReferenceConsumerStorage", self._connection_manager).due_reference_steps(batch, retry)

    async def claim_reference_step(self: SqlStorageWrapper, organization: UUID, step: UUID, claim: UUID, expires: datetime) -> bool:
        return await cast("ReferenceConsumerStorage", self._connection_manager).claim_reference_step(organization, step, claim, expires)

    async def acknowledge_reference_step(self: SqlStorageWrapper, organization: UUID, operation: UUID, step: UUID, claim: UUID, error: str | None, retry: datetime | None) -> bool:
        return await cast("ReferenceConsumerStorage", self._connection_manager).acknowledge_reference_step(organization, operation, step, claim, error, retry)

    async def schedule_reference_retry(self: SqlStorageWrapper, organization: UUID, consumer: UUID, owner: UUID, operation: UUID, generation: UUID) -> bool:
        return await cast("ReferenceConsumerStorage", self._connection_manager).schedule_reference_retry(organization, consumer, owner, operation, generation)

    async def visible_reference_attachment(self: SqlStorageWrapper, organization: UUID, owner: UUID, target: ReferenceObject, candidate: ReferenceCandidate) -> ReferenceAttachmentCoreEntity | None:
        return await cast("ReferenceConsumerStorage", self._connection_manager).visible_reference_attachment(organization, owner, target, candidate)
