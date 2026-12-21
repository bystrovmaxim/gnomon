"""Named owner methods on an existing connection, with transaction control left to its caller."""

from datetime import datetime
from typing import TYPE_CHECKING, cast
from uuid import UUID

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity
from maxitor_plugin_sdk.installation_write_storage import InstallationWriteStorageWrapper
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import ProtectedReferenceCoreEntity
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.storage.reference_owner_storage import ReferenceOwnerStorage

OWNER_ENTITIES = (
    InstallationSelectionCoreEntity,
    ReferenceAdmissionCoreEntity,
    ReferenceTargetCoreEntity,
    ProtectedReferenceCoreEntity,
    ReferenceDecisionCoreEntity,
    ReferenceRepairAttemptCoreEntity,
    ReferenceOutcomeEnumEntity,
    ReferenceStepEnumEntity,
    ReferenceReasonEnumEntity,
)


@meta(description="Owner reads and writes on the calling action's transaction")
@entities(*OWNER_ENTITIES)
class ReferenceOwnerStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["ReferenceOwnerStorageWrapper"]:
        return cls

    lock_write_selection = InstallationWriteStorageWrapper.lock_write_selection

    async def reference_admission(self: SqlStorageWrapper, organization: UUID, installation: UUID | None = None) -> ReferenceAdmissionCoreEntity | None:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_admission(organization, installation)

    async def reference_target(self: SqlStorageWrapper, organization: UUID, installation: UUID, lifetime: UUID, lock: bool = False) -> ReferenceTargetCoreEntity | None:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_target(organization, installation, lifetime, lock)

    async def reference_targets(self: SqlStorageWrapper, organization: UUID, installation: UUID, target_type: str, keys: tuple[str, ...]) -> tuple[ReferenceTargetCoreEntity, ...]:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_targets(organization, installation, target_type, keys)

    async def create_reference_target(self: SqlStorageWrapper, target: ReferenceTargetCoreEntity) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).create_reference_target(target)

    async def close_reference_targets(self: SqlStorageWrapper, organization: UUID, installation: UUID, lifetimes: tuple[UUID, ...], changed_at: datetime) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).close_reference_targets(organization, installation, lifetimes, changed_at)

    async def reference_in_use(self: SqlStorageWrapper, organization: UUID, lifetimes: tuple[UUID, ...]) -> ProtectedReferenceCoreEntity | None:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_in_use(organization, lifetimes)

    async def lock_reference_generation(self: SqlStorageWrapper, organization: UUID, owner: UUID, consumer: UUID, generation: UUID) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).lock_reference_generation(organization, owner, consumer, generation)

    async def reference_protection(self: SqlStorageWrapper, organization: UUID, consumer: UUID, generation: UUID) -> ProtectedReferenceCoreEntity | None:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_protection(organization, consumer, generation)

    async def add_reference_protection(self: SqlStorageWrapper, hold: ProtectedReferenceCoreEntity) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).add_reference_protection(hold)

    async def update_reference_protection(self: SqlStorageWrapper, hold: ProtectedReferenceCoreEntity) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).update_reference_protection(hold)

    async def reference_decisions(self: SqlStorageWrapper, organization: UUID, owner: UUID, consumer: UUID, generation: UUID) -> tuple[ReferenceDecisionCoreEntity, ...]:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_decisions(organization, owner, consumer, generation)

    async def add_reference_decision(self: SqlStorageWrapper, decision: ReferenceDecisionCoreEntity) -> None:
        await cast("ReferenceOwnerStorage", self._connection_manager).add_reference_decision(decision)

    async def reference_candidates(self: SqlStorageWrapper, organization: UUID, lifetime: UUID) -> tuple[ProtectedReferenceCoreEntity, ...]:
        return await cast("ReferenceOwnerStorage", self._connection_manager).reference_candidates(organization, lifetime)
