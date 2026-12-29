"""Owner operations explicitly bound to the concrete plugin's PostgresStorage."""

from datetime import datetime
from uuid import UUID

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from maxitor_plugin_sdk.installation_write_storage import InstallationWriteStorage
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import (
    ProtectedReferenceCoreEntity,
    ProtectedReferenceLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import (
    ReferenceAdmissionCoreEntity,
    ReferenceAdmissionLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import (
    OWNER_ENTITIES,
    ReferenceOwnerStorageWrapper,
)

OWNER = "reference_owner"


@meta(description="Publication lifetimes, protections and durable owner decisions")
@entities(*OWNER_ENTITIES)
class ReferenceOwnerStorage(PostgresStorage):
    @classmethod
    def get_wrapper_class(cls) -> type[ReferenceOwnerStorageWrapper]:
        return ReferenceOwnerStorageWrapper

    lock_write_selection = InstallationWriteStorage.lock_write_selection

    async def reference_admission(self: PostgresStorage, organization: UUID, installation: UUID | None = None) -> ReferenceAdmissionCoreEntity | None:
        """Share the admission gate with other writers and read it after waiting for maintenance."""
        if installation is None:
            rows = await self._fetch(
                "SELECT organization_plugin_id FROM reference_admissions WHERE organization_id=$1 LIMIT 2",
                (organization,),
            )
            if len(rows) != 1:
                return None
            installation = rows[0]["organization_plugin_id"]
        await self._execute(
            "SELECT pg_advisory_xact_lock_shared(hashtextextended($1::text,0))",
            (f"admission:{organization}:{installation}",),
        )
        row = await self._fetchrow(
            "SELECT id, organization_id, organization_plugin_id, admission_epoch, reference_admission_state,"
            " maintenance_operation_id, created_at, updated_at FROM reference_admissions"
            " WHERE organization_id=$1 AND organization_plugin_id=$2",
            (organization, installation),
        )
        if row is None:
            return None
        data = dict(row)
        return ReferenceAdmissionCoreEntity(state=ReferenceAdmissionLifecycle(data.pop("reference_admission_state")), **data)

    async def reference_target(self: PostgresStorage, organization: UUID, installation: UUID, lifetime: UUID, lock: bool = False) -> ReferenceTargetCoreEntity | None:
        """Read the exact lifetime, including a closed one during settlement."""
        row = await self._fetchrow(
            "SELECT id, organization_id, owner_organization_plugin_id, target_type, target_key, closed_at,"
            " created_at, updated_at FROM reference_targets"
            " WHERE organization_id=$1 AND owner_organization_plugin_id=$2 AND id=$3"
            + (" FOR UPDATE" if lock else ""),
            (organization, installation, lifetime),
        )
        return ReferenceTargetCoreEntity.partial(**row) if row else None

    async def reference_targets(self: PostgresStorage, organization: UUID, installation: UUID, target_type: str, keys: tuple[str, ...]) -> tuple[ReferenceTargetCoreEntity, ...]:
        """Lock every requested live object in the same order for every caller."""
        rows = await self._fetch(
            "SELECT id, organization_id, owner_organization_plugin_id, target_type, target_key, closed_at,"
            " created_at, updated_at FROM reference_targets"
            " WHERE organization_id=$1 AND owner_organization_plugin_id=$2 AND target_type=$3"
            " AND target_key=ANY($4::text[]) AND closed_at IS NULL ORDER BY id FOR UPDATE",
            (organization, installation, target_type, keys),
        )
        return tuple(ReferenceTargetCoreEntity.partial(**row) for row in rows)

    async def create_reference_target(self: PostgresStorage, target: ReferenceTargetCoreEntity) -> None:
        await self._execute(
            "INSERT INTO reference_targets (id, organization_id, owner_organization_plugin_id, target_type,"
            " target_key, closed_at, created_at, updated_at) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
            (target.id, target.organization_id, target.owner_organization_plugin_id, target.target_type,
             target.target_key, target.closed_at, target.created_at, target.updated_at),
        )

    async def close_reference_targets(self: PostgresStorage, organization: UUID, installation: UUID, lifetimes: tuple[UUID, ...], changed_at: datetime) -> None:
        changed = await self._execute(
            "UPDATE reference_targets SET closed_at=$4, updated_at=$4"
            " WHERE organization_id=$1 AND owner_organization_plugin_id=$2 AND id=ANY($3::uuid[]) AND closed_at IS NULL",
            (organization, installation, lifetimes, changed_at),
        )
        if changed != f"UPDATE {len(lifetimes)}":
            raise ValueError("target lifetime changed while locked")

    async def reference_in_use(self: PostgresStorage, organization: UUID, lifetimes: tuple[UUID, ...]) -> ProtectedReferenceCoreEntity | None:
        """A separate statement after all target locks observes any newly committed reservation."""
        row = await self._fetchrow(
            "SELECT id, organization_id, reference_target_id FROM protected_references"
            " WHERE organization_id=$1 AND reference_target_id=ANY($2::uuid[])"
            " AND protected_reference_state IN ('reserved','confirmed') ORDER BY reference_target_id LIMIT 1",
            (organization, lifetimes),
        )
        if row is None:
            return None
        return ProtectedReferenceCoreEntity.partial(
            id=row["id"], organization_id=row["organization_id"], reference_target=AssociationOne(id=row["reference_target_id"])
        )

    async def lock_reference_generation(self: PostgresStorage, organization: UUID, owner: UUID, consumer: UUID, generation: UUID) -> None:
        """Serialize competing steps even before a reservation or cancellation exists."""
        await self._execute(
            "SELECT pg_advisory_xact_lock(hashtextextended($1::text,0))",
            (f"generation:{organization}:{owner}:{consumer}:{generation}",),
        )

    async def reference_protection(self: PostgresStorage, organization: UUID, consumer: UUID, generation: UUID) -> ProtectedReferenceCoreEntity | None:
        row = await self._fetchrow(
            "SELECT id, organization_id, reference_target_id, consumer_organization_plugin_id, reference_source_id,"
            " reference_slot_id, reference_attachment_id, reference_operation_id, protected_reference_state,"
            " source_type, source_key, relation, slot_key, created_at, updated_at FROM protected_references"
            " WHERE organization_id=$1 AND consumer_organization_plugin_id=$2 AND reference_attachment_id=$3 FOR UPDATE",
            (organization, consumer, generation),
        )
        if row is None:
            return None
        data = dict(row)
        return ProtectedReferenceCoreEntity(
            reference_target=AssociationOne(id=data.pop("reference_target_id")),
            state=ProtectedReferenceLifecycle(data.pop("protected_reference_state")), **data,
        )

    async def add_reference_protection(self: PostgresStorage, hold: ProtectedReferenceCoreEntity) -> None:
        await self._execute(
            "INSERT INTO protected_references (id, organization_id, reference_target_id, consumer_organization_plugin_id,"
            " reference_source_id, reference_slot_id, reference_attachment_id, reference_operation_id,"
            " protected_reference_state, source_type, source_key, relation, slot_key, created_at, updated_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)",
            (hold.id, hold.organization_id, hold.reference_target.id, hold.consumer_organization_plugin_id,
             hold.reference_source_id, hold.reference_slot_id, hold.reference_attachment_id, hold.reference_operation_id,
             hold.state.current_state, hold.source_type, hold.source_key, hold.relation, hold.slot_key,
             hold.created_at, hold.updated_at),
        )

    async def update_reference_protection(self: PostgresStorage, hold: ProtectedReferenceCoreEntity) -> None:
        changed = await self._execute(
            "UPDATE protected_references SET protected_reference_state=$3, updated_at=$4"
            " WHERE organization_id=$1 AND id=$2",
            (hold.organization_id, hold.id, hold.state.current_state, hold.updated_at),
        )
        if changed != "UPDATE 1":
            raise ValueError("missing protection while locked")

    async def reference_decisions(self: PostgresStorage, organization: UUID, owner: UUID, consumer: UUID, generation: UUID) -> tuple[ReferenceDecisionCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT id, organization_id, owner_organization_plugin_id, consumer_organization_plugin_id,"
            " reference_operation_id, reference_attachment_id, reference_step_code, reference_outcome_code,"
            " request_fingerprint, created_at, updated_at FROM reference_decisions"
            " WHERE organization_id=$1 AND owner_organization_plugin_id=$2 AND consumer_organization_plugin_id=$3"
            " AND reference_attachment_id=$4 ORDER BY reference_step_code",
            (organization, owner, consumer, generation),
        )
        decisions = []
        for row in rows:
            data = dict(row)
            step = ReferenceStepEnumEntity.by_code(data.pop("reference_step_code"))
            outcome = ReferenceOutcomeEnumEntity.by_code(data.pop("reference_outcome_code"))
            decisions.append(ReferenceDecisionCoreEntity(
                reference_step=AssociationOne(id=step.code, entity=step),
                reference_outcome=AssociationOne(id=outcome.code, entity=outcome),
                **data,
            ))
        return tuple(decisions)

    async def add_reference_decision(self: PostgresStorage, decision: ReferenceDecisionCoreEntity) -> None:
        await self._execute(
            "INSERT INTO reference_decisions (id, organization_id, owner_organization_plugin_id,"
            " consumer_organization_plugin_id, reference_operation_id, reference_attachment_id, reference_step_code,"
            " reference_outcome_code, request_fingerprint, created_at, updated_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)",
            (decision.id, decision.organization_id, decision.owner_organization_plugin_id,
             decision.consumer_organization_plugin_id, decision.reference_operation_id, decision.reference_attachment_id,
             decision.reference_step.code, decision.reference_outcome.code, decision.request_fingerprint,
             decision.created_at, decision.updated_at),
        )

    async def reference_candidates(self: PostgresStorage, organization: UUID, lifetime: UUID) -> tuple[ProtectedReferenceCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT id, organization_id, consumer_organization_plugin_id, reference_source_id, reference_slot_id,"
            " reference_attachment_id, source_type, source_key, relation, slot_key FROM protected_references"
            " WHERE organization_id=$1 AND reference_target_id=$2"
            " AND protected_reference_state IN ('reserved','confirmed') ORDER BY id LIMIT 100",
            (organization, lifetime),
        )
        return tuple(ProtectedReferenceCoreEntity.partial(**row) for row in rows)

    async def pending_references(self: PostgresStorage, organization: UUID, owner: UUID) -> tuple[ProtectedReferenceCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT r.id, r.organization_id, r.consumer_organization_plugin_id, r.reference_operation_id,"
            " r.reference_attachment_id, r.created_at FROM protected_references r"
            " JOIN reference_targets t ON t.organization_id=r.organization_id AND t.id=r.reference_target_id"
            " WHERE r.organization_id=$1 AND t.owner_organization_plugin_id=$2 AND r.protected_reference_state='reserved'"
            " ORDER BY r.created_at, r.id LIMIT 32", (organization, owner),
        )
        return tuple(ProtectedReferenceCoreEntity.partial(**dict(row)) for row in rows)

    async def reference_attempt(
        self: PostgresStorage, organization: UUID, owner: UUID, consumer: UUID, attempt: UUID,
    ) -> ReferenceRepairAttemptCoreEntity | None:
        row = await self._fetchrow(
            "SELECT id, organization_id, owner_organization_plugin_id, consumer_organization_plugin_id, actor_id,"
            " attempt_id, reference_operation_id, reference_attachment_id, reference_reason_code, reference_outcome_code,"
            " observed_decision, reason, created_at, updated_at FROM reference_repair_attempts WHERE organization_id=$1"
            " AND owner_organization_plugin_id=$2 AND consumer_organization_plugin_id=$3 AND attempt_id=$4",
            (organization, owner, consumer, attempt),
        )
        if row is None:
            return None
        data = dict(row)
        reason = ReferenceReasonEnumEntity.by_code(data.pop("reference_reason_code"))
        outcome = ReferenceOutcomeEnumEntity.by_code(data.pop("reference_outcome_code"))
        return ReferenceRepairAttemptCoreEntity(
            reference_reason=AssociationOne(id=reason.code, entity=reason),
            reference_outcome=AssociationOne(id=outcome.code, entity=outcome), **data,
        )

    async def record_reference_attempt(self: PostgresStorage, record: ReferenceRepairAttemptCoreEntity) -> None:
        await self._execute(
            "INSERT INTO reference_repair_attempts (id, organization_id, owner_organization_plugin_id,"
            " consumer_organization_plugin_id, reference_operation_id, reference_attachment_id, actor_id, attempt_id,"
            " reference_reason_code, reference_outcome_code, observed_decision, reason, created_at, updated_at)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)",
            (record.id, record.organization_id, record.owner_organization_plugin_id, record.consumer_organization_plugin_id,
             record.reference_operation_id, record.reference_attachment_id, record.actor_id, record.attempt_id,
             record.reference_reason.code, record.reference_outcome.code, record.observed_decision, record.reason,
             record.created_at, record.updated_at),
        )
