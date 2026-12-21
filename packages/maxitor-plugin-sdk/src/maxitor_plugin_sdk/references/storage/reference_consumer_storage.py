"""Consumer persistence on the plugin's own physical PostgreSQL session."""

from datetime import datetime
from uuid import UUID, uuid4

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity
from maxitor_plugin_sdk.installation_write_storage import InstallationWriteStorage
from maxitor_plugin_sdk.references.model.reference_action_enum_entity import ReferenceActionEnumEntity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import (
    ReferenceAttachmentCoreEntity,
    ReferenceAttachmentLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_error_enum_entity import ReferenceErrorEnumEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
    ReferenceOperationLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.reference_candidate import ReferenceCandidate
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import (
    CONSUMER_ENTITIES,
    ReferenceConsumerStorageWrapper,
)
from maxitor_plugin_sdk.references.storage.reference_owner_storage import ReferenceOwnerStorage

CONSUMER = "reference_consumer"


@meta(description="Local lifetimes, versioned slots and durable consumer operations")
@entities(*CONSUMER_ENTITIES)
class ReferenceConsumerStorage(PostgresStorage):
    @classmethod
    def get_wrapper_class(cls) -> type[ReferenceConsumerStorageWrapper]:
        return ReferenceConsumerStorageWrapper

    lock_write_selection = InstallationWriteStorage.lock_write_selection

    reference_admission = ReferenceOwnerStorage.reference_admission

    async def create_reference_source(self: PostgresStorage, organization: UUID, consumer: UUID, source: ReferenceObject) -> None:
        await self._execute(
            "INSERT INTO reference_sources (organization_id,id,consumer_organization_plugin_id,source_type,source_key,created_at)"
            " VALUES ($1,$2,$3,$4,$5,now())",
            (organization, source.lifetime, consumer, source.type, source.key),
        )

    async def create_reference_slot(self: PostgresStorage, organization: UUID, source: UUID, relation: str, slot: ReferenceSlot) -> None:
        await self._execute(
            "INSERT INTO reference_slots (organization_id,id,reference_source_id,relation,slot_key,slot_version,created_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,now())",
            (organization, slot.id, source, relation, slot.key, slot.version),
        )

    async def reference_source(self: PostgresStorage, organization: UUID, consumer: UUID, source: UUID, lock: bool = False) -> ReferenceSourceCoreEntity | None:
        row = await self._fetchrow(
            "SELECT organization_id,id,consumer_organization_plugin_id,source_type,source_key,closed_at,created_at,updated_at"
            " FROM reference_sources WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND id=$3"
            + (" FOR UPDATE" if lock else ""),
            (organization, consumer, source),
        )
        return ReferenceSourceCoreEntity.partial(**row) if row else None

    async def close_reference_source(self: PostgresStorage, organization: UUID, consumer: UUID, source: UUID) -> None:
        result = await self._execute(
            "UPDATE reference_sources SET closed_at=now(),updated_at=now()"
            " WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND id=$3 AND closed_at IS NULL",
            (organization, consumer, source),
        )
        if result != "UPDATE 1":
            raise ValueError("source changed under lock")

    async def reference_slots(self: PostgresStorage, organization: UUID, source: UUID, slot: UUID | None = None, lock: bool = False) -> tuple[ReferenceSlotCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT organization_id,id,relation,slot_key,slot_version,created_at,updated_at FROM reference_slots"
            " WHERE organization_id=$1 AND reference_source_id=$2 AND ($3::uuid IS NULL OR id=$3) ORDER BY id"
            + (" FOR UPDATE" if lock else ""),
            (organization, source, slot),
        )
        return tuple(ReferenceSlotCoreEntity.partial(reference_source=AssociationOne(id=source), **row) for row in rows)

    async def advance_reference_slot(self: PostgresStorage, organization: UUID, slot: UUID, expected: int) -> None:
        result = await self._execute(
            "UPDATE reference_slots SET slot_version=slot_version+1,updated_at=now()"
            " WHERE organization_id=$1 AND id=$2 AND slot_version=$3",
            (organization, slot, expected),
        )
        if result != "UPDATE 1":
            raise ValueError("slot changed under lock")

    async def reference_attachment(self: PostgresStorage, organization: UUID, slot: UUID, generation: UUID | None = None) -> ReferenceAttachmentCoreEntity | None:
        """Return the current generation or the named record, including a terminal one."""
        row = await self._fetchrow(
            "SELECT organization_id,id,owner_organization_plugin_id,owner_passport_id,target_type,target_key,"
            "reference_target_id,reference_attachment_state,created_at,updated_at FROM reference_attachments"
            " WHERE organization_id=$1 AND reference_slot_id=$2 AND "
            + ("reference_attachment_state='current'" if generation is None else "id=$3"),
            (organization, slot) if generation is None else (organization, slot, generation),
        )
        if not row:
            return None
        data = dict(row)
        return ReferenceAttachmentCoreEntity.partial(
            reference_slot=AssociationOne(id=slot), state=ReferenceAttachmentLifecycle(data.pop("reference_attachment_state")), **data,
        )

    async def propose_reference_attachment(self: PostgresStorage, organization: UUID, slot: UUID, generation: UUID, owner: UUID, passport: str, target: ReferenceObject) -> None:
        await self._execute(
            "INSERT INTO reference_attachments (organization_id,id,reference_slot_id,owner_organization_plugin_id,"
            " owner_passport_id,target_type,target_key,reference_target_id,reference_attachment_state,created_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'proposed',now())",
            (organization, generation, slot, owner, passport, target.type, target.key, target.lifetime),
        )

    async def change_reference_attachment(self: PostgresStorage, organization: UUID, slot: UUID, generation: UUID, prior: str, outcome: str) -> None:
        result = await self._execute(
            "UPDATE reference_attachments SET reference_attachment_state=$5,updated_at=now()"
            " WHERE organization_id=$1 AND reference_slot_id=$2 AND id=$3 AND reference_attachment_state=$4",
            (organization, slot, generation, prior, outcome),
        )
        if result != "UPDATE 1":
            raise ValueError("generation changed under lock")

    async def reference_operations(self: PostgresStorage, organization: UUID, operation: UUID | None = None, slot: UUID | None = None, generation: UUID | None = None, lock: bool = False) -> tuple[ReferenceOperationCoreEntity, ...]:
        """Retrieve the exact attempt or its slot's durable history for a particular generation."""
        if operation is None and slot is None:
            raise ValueError("an operation or slot is required")
        if lock and operation is not None:
            await self._execute(
                "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
                (f"operation:{organization}:{operation}",),
            )
        rows = await self._fetch(
            "SELECT o.id,o.organization_id,o.organization_code,o.reference_slot_id,o.subject_reference_attachment_id,"
            " o.previous_reference_attachment_id,o.reference_action_code,o.expected_slot_version,o.request_fingerprint,"
            " o.reference_operation_state,o.retry_count,o.next_retry_at,o.last_error_code,o.actor_id,"
            " o.resulting_slot_version,o.created_at,o.updated_at,s.reference_source_id FROM reference_operations o"
            " JOIN reference_slots s ON s.organization_id=o.organization_id AND s.id=o.reference_slot_id"
            " WHERE o.organization_id=$1 AND ($2::uuid IS NULL OR o.id=$2) AND ($3::uuid IS NULL OR o.reference_slot_id=$3)"
            " AND ($4::uuid IS NULL OR o.subject_reference_attachment_id=$4 OR o.previous_reference_attachment_id=$4)"
            " ORDER BY o.id" + (" FOR UPDATE OF o" if lock else ""),
            (organization, operation, slot, generation),
        )
        records = []
        for row in rows:
            data = dict(row)
            previous = data.pop("previous_reference_attachment_id")
            action = ReferenceActionEnumEntity.by_code(data.pop("reference_action_code"))
            last = data.pop("last_error_code")
            source_slot = ReferenceSlotCoreEntity.partial(
                id=data.pop("reference_slot_id"), organization_id=organization,
                reference_source=AssociationOne(id=data.pop("reference_source_id")),
            )
            records.append(ReferenceOperationCoreEntity.partial(
                reference_slot=AssociationOne(id=source_slot.id, entity=source_slot),
                subject_reference_attachment=AssociationOne(id=data.pop("subject_reference_attachment_id")),
                previous_reference_attachment=AssociationOne(id=previous) if previous else None,
                reference_action=AssociationOne(id=action.code, entity=action),
                last_error=AssociationOne(id=last, entity=ReferenceErrorEnumEntity.by_code(last)) if last else None,
                state=ReferenceOperationLifecycle(data.pop("reference_operation_state")), **data,
            ))
        return tuple(records)

    async def add_reference_operation(self: PostgresStorage, record: ReferenceOperationCoreEntity) -> None:
        await self._execute(
            "INSERT INTO reference_operations (organization_id,id,organization_code,reference_slot_id,"
            " subject_reference_attachment_id,previous_reference_attachment_id,reference_action_code,"
            " expected_slot_version,request_fingerprint,reference_operation_state,retry_count,next_retry_at,"
            " actor_id,resulting_slot_version,created_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,0,$11,$12,$13,now())",
            (record.organization_id, record.id, record.organization_code, record.reference_slot.id,
             record.subject_reference_attachment.id,
             record.previous_reference_attachment.id if record.previous_reference_attachment else None,
             record.reference_action.code, record.expected_slot_version, record.request_fingerprint,
             record.state.current_state, record.next_retry_at, record.actor_id, record.resulting_slot_version),
        )

    async def finish_reference_operation(self: PostgresStorage, organization: UUID, operation: UUID, outcome: str, version: int | None) -> None:
        result = await self._execute(
            "UPDATE reference_operations SET reference_operation_state=$3,resulting_slot_version=$4,next_retry_at=now(),"
            " retry_count=0,last_error_code=NULL,updated_at=now()"
            " WHERE organization_id=$1 AND id=$2 AND reference_operation_state='prepared'",
            (organization, operation, outcome, version),
        )
        if result != "UPDATE 1":
            raise ValueError("operation already has a terminal outcome")
        await self._execute(
            "UPDATE reference_steps SET acknowledged_at=now(),claim_id=NULL,claim_expires_at=NULL,updated_at=now()"
            " WHERE organization_id=$1 AND reference_operation_id=$2 AND reference_step_code='reserve' AND acknowledged_at IS NULL",
            (organization, operation),
        )

    async def add_reference_step(self: PostgresStorage, organization: UUID, operation: UUID, generation: UUID, step: str) -> None:
        await self._execute(
            "INSERT INTO reference_steps (organization_id,id,reference_operation_id,reference_attachment_id,"
            " reference_step_code,created_at) VALUES ($1,$2,$3,$4,$5,now())",
            (organization, uuid4(), operation, generation, step),
        )

    async def reference_steps(self: PostgresStorage, organization: UUID, operation: UUID, lock: bool = False) -> tuple[ReferenceStepCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT id,organization_id,reference_attachment_id,reference_step_code,acknowledged_at,"
            " claim_id,claim_expires_at,created_at,updated_at FROM reference_steps"
            " WHERE organization_id=$1 AND reference_operation_id=$2 ORDER BY id" + (" FOR UPDATE" if lock else ""),
            (organization, operation),
        )
        records = []
        for row in rows:
            data = dict(row)
            code = ReferenceStepEnumEntity.by_code(data.pop("reference_step_code"))
            records.append(ReferenceStepCoreEntity(
                reference_operation=AssociationOne(id=operation), reference_attachment=AssociationOne(id=data.pop("reference_attachment_id")),
                reference_step=AssociationOne(id=code.code, entity=code), **data,
            ))
        return tuple(records)

    async def recovery_selections(self: PostgresStorage, organizations: tuple[UUID, ...]) -> tuple[InstallationSelectionCoreEntity, ...]:
        """Read the deployment's current authority at the start of an internal recovery attempt."""
        rows = await self._fetch(
            "SELECT org.id AS organization_id, w.installation_id AS id, w.release_id, w.state, w.enabled_since"
            " FROM unnest($1::uuid[]) org(id) CROSS JOIN LATERAL plugin_write_selection(org.id) w",
            (organizations,),
        )
        return tuple(InstallationSelectionCoreEntity(**row) for row in rows)

    async def due_reference_steps(self: PostgresStorage, batch: int, retry: bool = False) -> tuple[ReferenceStepCoreEntity, ...]:
        """Bound discovery only. Every writer rechecks admission, outcome and claims after locking."""
        rows = await self._fetch(
            "SELECT step.id, step.organization_id,step.reference_operation_id,step.reference_attachment_id,"
            " step.reference_step_code,src.consumer_organization_plugin_id,src.id AS source_id,s.id AS slot_id"
            " FROM reference_operations op"
            " JOIN reference_steps step ON step.organization_id=op.organization_id AND step.reference_operation_id=op.id"
            " JOIN reference_slots s ON s.organization_id=op.organization_id AND s.id=op.reference_slot_id"
            " JOIN reference_sources src ON src.organization_id=s.organization_id AND src.id=s.reference_source_id"
            " JOIN reference_admissions adm ON adm.organization_id=src.organization_id"
            " AND adm.organization_plugin_id=src.consumer_organization_plugin_id AND adm.reference_admission_state='open'"
            " WHERE step.acknowledged_at IS NULL AND (step.claim_id IS NULL OR step.claim_expires_at<=now())"
            " AND (op.next_retry_at<=now() OR ($1 AND op.next_retry_at IS NULL))"
            " AND (step.reference_step_code<>'release' OR op.reference_action_code<>'replace' OR EXISTS ("
            " SELECT 1 FROM reference_steps c WHERE c.organization_id=op.organization_id AND c.reference_operation_id=op.id"
            " AND c.reference_attachment_id=op.subject_reference_attachment_id AND c.reference_step_code='confirm'"
            " AND c.acknowledged_at IS NOT NULL)) ORDER BY op.next_retry_at,op.id LIMIT $2",
            (retry, batch),
        )
        records = []
        for row in rows:
            source = ReferenceSourceCoreEntity.partial(
                id=row["source_id"], organization_id=row["organization_id"],
                consumer_organization_plugin_id=row["consumer_organization_plugin_id"],
            )
            slot = ReferenceSlotCoreEntity.partial(id=row["slot_id"], reference_source=AssociationOne(id=source.id, entity=source))
            operation = ReferenceOperationCoreEntity.partial(
                id=row["reference_operation_id"], reference_slot=AssociationOne(id=slot.id, entity=slot)
            )
            step = ReferenceStepEnumEntity.by_code(row["reference_step_code"])
            records.append(ReferenceStepCoreEntity.partial(
                id=row["id"], organization_id=row["organization_id"], reference_operation=AssociationOne(id=operation.id, entity=operation),
                reference_attachment=AssociationOne(id=row["reference_attachment_id"]), reference_step=AssociationOne(id=step.code, entity=step),
            ))
        return tuple(records)

    async def claim_reference_step(self: PostgresStorage, organization: UUID, step: UUID, claim: UUID, expires: datetime) -> bool:
        result = await self._execute(
            "UPDATE reference_steps SET claim_id=$3,claim_expires_at=$4,updated_at=now()"
            " WHERE organization_id=$1 AND id=$2 AND acknowledged_at IS NULL AND (claim_id IS NULL OR claim_expires_at<=now())",
            (organization, step, claim, expires),
        )
        return result == "UPDATE 1"

    async def acknowledge_reference_step(self: PostgresStorage, organization: UUID, operation: UUID, step: UUID, claim: UUID, error: str | None, retry: datetime | None) -> bool:
        result = await self._execute(
            "UPDATE reference_steps SET acknowledged_at=CASE WHEN $5 THEN now() ELSE NULL END,"
            " claim_id=NULL,claim_expires_at=NULL,updated_at=now()"
            " WHERE organization_id=$1 AND reference_operation_id=$2 AND id=$3 AND claim_id=$4"
            " AND claim_expires_at>now() AND acknowledged_at IS NULL",
            (organization, operation, step, claim, error is None),
        )
        if result != "UPDATE 1":
            return False
        await self._execute(
            "UPDATE reference_operations SET retry_count=CASE WHEN $3::text IS NULL THEN 0 ELSE retry_count+1 END,"
            " next_retry_at=CASE WHEN $3::text IS NOT NULL THEN $4::timestamptz"
            " WHEN EXISTS (SELECT 1 FROM reference_steps WHERE organization_id=$1 AND reference_operation_id=$2"
            " AND acknowledged_at IS NULL) THEN now() ELSE NULL END, last_error_code=$3,updated_at=now()"
            " WHERE organization_id=$1 AND id=$2",
            (organization, operation, error, retry),
        )
        return True

    async def schedule_reference_retry(self: PostgresStorage, organization: UUID, consumer: UUID, owner: UUID, operation: UUID, generation: UUID) -> bool:
        result = await self._execute(
            "UPDATE reference_operations op SET retry_count=0,next_retry_at=now(),updated_at=now()"
            " WHERE op.organization_id=$1 AND op.id=$4 AND op.next_retry_at IS NULL AND op.retry_count>0 AND EXISTS ("
            " SELECT 1 FROM reference_slots s JOIN reference_sources src ON src.organization_id=s.organization_id AND src.id=s.reference_source_id"
            " JOIN reference_attachments att ON att.organization_id=s.organization_id AND att.reference_slot_id=s.id"
            " JOIN reference_steps step ON step.organization_id=s.organization_id AND step.reference_attachment_id=att.id"
            " WHERE s.organization_id=op.organization_id AND s.id=op.reference_slot_id AND src.consumer_organization_plugin_id=$2"
            " AND att.owner_organization_plugin_id=$3 AND step.reference_operation_id=op.id AND step.acknowledged_at IS NULL"
            " AND att.id=$5 AND (step.claim_id IS NULL OR step.claim_expires_at<=now()))",
            (organization, consumer, owner, operation, generation),
        )
        return result == "UPDATE 1"

    async def visible_reference_attachment(self: PostgresStorage, organization: UUID, owner: UUID, target: ReferenceObject, candidate: ReferenceCandidate) -> ReferenceAttachmentCoreEntity | None:
        """Match the entire private candidate against one committed live use, never a proposed or removed record."""
        row = await self._fetchrow(
            "SELECT a.id,a.organization_id,a.owner_passport_id FROM reference_attachments a"
            " JOIN reference_slots s ON s.organization_id=a.organization_id AND s.id=a.reference_slot_id"
            " JOIN reference_sources src ON src.organization_id=s.organization_id AND src.id=s.reference_source_id"
            " WHERE a.organization_id=$1 AND a.owner_organization_plugin_id=$2 AND a.reference_target_id=$3"
            " AND a.target_type=$4 AND a.target_key=$5 AND a.reference_attachment_state='current' AND a.id=$6"
            " AND s.id=$7 AND s.slot_key=$8 AND s.relation=$9 AND src.consumer_organization_plugin_id=$10"
            " AND src.id=$11 AND src.source_type=$12 AND src.source_key=$13 AND src.closed_at IS NULL",
            (organization, owner, target.lifetime, target.type, target.key, candidate.generation, candidate.slot_id,
             candidate.slot_key, candidate.relation, candidate.consumer_organization_plugin_id,
             candidate.source.lifetime, candidate.source.type, candidate.source.key),
        )
        return ReferenceAttachmentCoreEntity.partial(**row) if row else None
