"""One reviewed local schema, with ordinary reader privileges for inventory and import."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from maxitor_plugin_sdk.plugin_schema import reference_layout
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import (
    ProtectedReferenceCoreEntity,
    ProtectedReferenceLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import (
    ReferenceAdmissionCoreEntity,
    ReferenceAdmissionLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import (
    ReferenceAttachmentCoreEntity,
    ReferenceAttachmentLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
    ReferenceOperationLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage_wrapper import (
    MAINTENANCE_ENTITIES,
    ReferenceMaintenanceStorageWrapper,
)
from maxitor_plugin_sdk.references.storage.reference_owner_storage import ReferenceOwnerStorage

MAINTENANCE = "reference_maintenance"
_TABLES: dict[str, tuple[type[BaseCoreEntity], tuple[str, ...]]] = {
    "reference_targets": (ReferenceTargetCoreEntity, ()),
    "protected_references": (ProtectedReferenceCoreEntity, ("reference_target_id",)),
    "reference_decisions": (ReferenceDecisionCoreEntity, ("reference_step_code", "reference_outcome_code")),
    "reference_repair_attempts": (ReferenceRepairAttemptCoreEntity, ("reference_reason_code", "reference_outcome_code")),
    "reference_sources": (ReferenceSourceCoreEntity, ()),
    "reference_slots": (ReferenceSlotCoreEntity, ("reference_source_id",)),
    "reference_attachments": (ReferenceAttachmentCoreEntity, ("reference_slot_id",)),
    "reference_operations": (
        ReferenceOperationCoreEntity,
        ("reference_slot_id", "subject_reference_attachment_id", "previous_reference_attachment_id", "reference_action_code", "last_error_code"),
    ),
    "reference_steps": (ReferenceStepCoreEntity, ("reference_operation_id", "reference_attachment_id", "reference_step_code")),
}


@meta(description="Private reference inventory for one installation of one reviewed release")
@entities(*MAINTENANCE_ENTITIES)
class ReferenceMaintenanceStorage(PostgresStorage):
    def __init__(self, participant: ReferenceParticipant, *, schema: str, user: str, **connection: Any) -> None:
        super().__init__(**connection)
        self.participant = participant
        self.schema = schema
        self.user = user

    @classmethod
    def get_wrapper_class(cls) -> type[ReferenceMaintenanceStorageWrapper]:
        return ReferenceMaintenanceStorageWrapper

    reference_admission = ReferenceOwnerStorage.reference_admission
    create_reference_target = ReferenceOwnerStorage.create_reference_target
    add_reference_protection = ReferenceOwnerStorage.add_reference_protection
    add_reference_decision = ReferenceOwnerStorage.add_reference_decision

    async def lock_inventory(self, organization: UUID, installation: UUID) -> None:
        await self._execute("SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))", (f"admission:{organization}:{installation}",))

    @asynccontextmanager
    async def isolated(self, participant: ReferenceParticipant, *, read_only: bool = False) -> AsyncIterator[None]:
        if participant != self.participant:
            raise ValueError("wrong reference participant")
        await self.begin()
        try:
            if read_only:
                await self._execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if not await self._fetchval(
                "SELECT current_user::text=$1 AND current_schema()::text=$2", (self.user, self.schema),
            ):
                raise ValueError("wrong reference maintenance connection")
            await self._execute("SET LOCAL search_path TO " + '"' + self.schema.replace('"', '""') + '"')
            yield
            await self.commit()
        except BaseException:
            await self.rollback()
            raise

    async def verify_caller(self, party: ReferenceParticipant, operation: UUID, pid: int) -> None:
        """Observe the two exclusive keys in this database without waiting on the caller's lock."""
        keys = [f"admission:{party.organization_id}:{party.installation_id}", f"removal:{party.organization_id}:{operation}"]
        if not await self._fetchval(
            """SELECT NOT EXISTS (
                 SELECT FROM unnest($1::text[]) k WHERE NOT EXISTS (
                   SELECT FROM pg_locks WHERE locktype='advisory' AND pid=$2 AND granted AND mode='ExclusiveLock'
                     AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
                     AND objsubid=1 AND classid::bigint=((hashtextextended(k,0) >> 32) & 4294967295)
                     AND objid::bigint=(hashtextextended(k,0) & 4294967295)))""",
            (keys, pid),
        ):
            raise ValueError("missing reference admission guards")

    async def observed_admission(self, party: ReferenceParticipant) -> ReferenceAdmissionCoreEntity:
        """Read only the gate of the reviewed installation, including an inactive release."""
        row = await self._fetchrow(
            """SELECT id, organization_id, organization_plugin_id, maintenance_operation_id, admission_epoch,
                      reference_admission_state, created_at, updated_at FROM reference_admissions
               WHERE organization_id=$1 AND organization_plugin_id=$2""",
            (party.organization_id, party.installation_id),
        )
        if row is None:
            raise ValueError("missing reference admission")
        data = dict(row)
        return ReferenceAdmissionCoreEntity(state=ReferenceAdmissionLifecycle(data.pop("reference_admission_state")), **data)

    async def hold(self, organization: UUID, installation: UUID, epoch: int, operation: UUID) -> ReferenceAdmissionCoreEntity:
        """Only the deployment login can update admission. Drain shared local writers before checking the epoch."""
        await self.lock_inventory(organization, installation)
        row = await self._fetchrow(
            """UPDATE reference_admissions SET reference_admission_state='held', maintenance_operation_id=$3,
                     admission_epoch=admission_epoch+1, updated_at=clock_timestamp()
               WHERE organization_id=$1 AND organization_plugin_id=$2 AND admission_epoch=$4
                 AND (reference_admission_state='open' OR maintenance_operation_id IS NULL)
               RETURNING id, organization_id, organization_plugin_id, maintenance_operation_id, admission_epoch, created_at, updated_at""",
            (organization, installation, operation, epoch),
        )
        if row is None:
            raise ValueError("stale reference admission")
        return ReferenceAdmissionCoreEntity(state=ReferenceAdmissionLifecycle("held"), **row)

    async def resume(self, party: ReferenceParticipant, operation: UUID, epoch: int) -> None:
        await self.lock_inventory(party.organization_id, party.installation_id)
        changed = await self._execute(
            """UPDATE reference_admissions SET reference_admission_state='open', maintenance_operation_id=NULL,
                        admission_epoch=admission_epoch+1, updated_at=clock_timestamp()
               WHERE organization_id=$1 AND organization_plugin_id=$2 AND reference_admission_state='held'
                 AND maintenance_operation_id=$3 AND admission_epoch=$4""",
            (party.organization_id, party.installation_id, operation, epoch),
        )
        if changed != "UPDATE 1":
            raise ValueError("stale reference admission")

    async def held_records(self, organization: UUID) -> tuple[BaseCoreEntity, ...]:
        """Load explicit persisted fields, including terminal generations, receipts and claims."""
        records: list[BaseCoreEntity] = []
        layout = reference_layout(self.participant.roles)
        for table, (model, keys) in _TABLES.items():
            if table not in layout:
                continue
            columns = ",".join(layout[table])
            for row in await self._fetch(f'SELECT {columns} FROM "{table}" WHERE organization_id=$1 ORDER BY id', (organization,)):
                data = dict(row)
                if model is ProtectedReferenceCoreEntity:
                    data["state"] = ProtectedReferenceLifecycle(data.pop("protected_reference_state"))
                elif model is ReferenceAttachmentCoreEntity:
                    data["state"] = ReferenceAttachmentLifecycle(data.pop("reference_attachment_state"))
                elif model is ReferenceOperationCoreEntity:
                    data["state"] = ReferenceOperationLifecycle(data.pop("reference_operation_state"))
                for key in keys:
                    value = data.pop(key)
                    data[key.rpartition("_")[0]] = AssociationOne(id=value) if value is not None else None
                records.append(model.partial(**data))
        return tuple(records)

    async def import_slot(
        self, source: ReferenceSourceCoreEntity, slot: ReferenceSlotCoreEntity,
        attachment: ReferenceAttachmentCoreEntity, operation: ReferenceOperationCoreEntity,
    ) -> None:
        await self._execute(
            """INSERT INTO reference_sources
               (organization_id,id,consumer_organization_plugin_id,source_type,source_key,created_at)
               VALUES ($1,$2,$3,$4,$5,$6) ON CONFLICT (organization_id,id) DO NOTHING""",
            (source.organization_id, source.id, source.consumer_organization_plugin_id, source.source_type, source.source_key, source.created_at),
        )
        await self._execute(
            """INSERT INTO reference_slots (organization_id,id,reference_source_id,relation,slot_key,slot_version,created_at)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            (slot.organization_id, slot.id, slot.reference_source.id, slot.relation, slot.slot_key, slot.slot_version, slot.created_at),
        )
        await self._execute(
            """INSERT INTO reference_attachments (organization_id,id,reference_slot_id,owner_organization_plugin_id,owner_passport_id,
               target_type,target_key,reference_target_id,reference_attachment_state,created_at) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)""",
            (attachment.organization_id, attachment.id, attachment.reference_slot.id, attachment.owner_organization_plugin_id,
             attachment.owner_passport_id, attachment.target_type, attachment.target_key, attachment.reference_target_id,
             attachment.state.current_state, attachment.created_at),
        )
        await self._execute(
            """INSERT INTO reference_operations (organization_id,id,organization_code,reference_slot_id,subject_reference_attachment_id,
               reference_action_code,expected_slot_version,request_fingerprint,reference_operation_state,retry_count,resulting_slot_version,created_at)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
            (operation.organization_id, operation.id, operation.organization_code, operation.reference_slot.id,
             operation.subject_reference_attachment.id, operation.reference_action.id, operation.expected_slot_version,
             operation.request_fingerprint, operation.state.current_state, operation.retry_count,
             operation.resulting_slot_version, operation.created_at),
        )
