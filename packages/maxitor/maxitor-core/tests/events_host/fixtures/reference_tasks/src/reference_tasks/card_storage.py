"""One explicit AOA resource per plugin, with its domain and SDK operations on one session."""

from uuid import UUID

from maxitor_plugin_sdk.references import ReferenceConsumerStorage, ReferenceOwnerStorage

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage

from .card_core_entity import CardCoreEntity
from .card_storage_wrapper import ENTITIES, CardStorageWrapper
from .passport import DECLARED


@meta(description="Versioned cards, protected references and durable settlements")
@entities(*ENTITIES)
class CardStorage(PostgresStorage):
    @classmethod
    def get_wrapper_class(cls) -> type[CardStorageWrapper]:
        return CardStorageWrapper

    create_reference_source = ReferenceConsumerStorage.create_reference_source
    create_reference_slot = ReferenceConsumerStorage.create_reference_slot
    reference_source = ReferenceConsumerStorage.reference_source
    close_reference_source = ReferenceConsumerStorage.close_reference_source
    reference_slots = ReferenceConsumerStorage.reference_slots
    advance_reference_slot = ReferenceConsumerStorage.advance_reference_slot
    reference_attachment = ReferenceConsumerStorage.reference_attachment
    propose_reference_attachment = ReferenceConsumerStorage.propose_reference_attachment
    change_reference_attachment = ReferenceConsumerStorage.change_reference_attachment
    reference_operations = ReferenceConsumerStorage.reference_operations
    add_reference_operation = ReferenceConsumerStorage.add_reference_operation
    finish_reference_operation = ReferenceConsumerStorage.finish_reference_operation
    add_reference_step = ReferenceConsumerStorage.add_reference_step
    reference_steps = ReferenceConsumerStorage.reference_steps
    due_reference_steps = ReferenceConsumerStorage.due_reference_steps
    claim_reference_step = ReferenceConsumerStorage.claim_reference_step
    acknowledge_reference_step = ReferenceConsumerStorage.acknowledge_reference_step
    schedule_reference_retry = ReferenceConsumerStorage.schedule_reference_retry
    visible_reference_attachment = ReferenceConsumerStorage.visible_reference_attachment
    recovery_selections = ReferenceConsumerStorage.recovery_selections
    lock_write_selection = ReferenceConsumerStorage.lock_write_selection
    reference_admission = ReferenceConsumerStorage.reference_admission

    if DECLARED.targets:
        reference_target = ReferenceOwnerStorage.reference_target
        reference_targets = ReferenceOwnerStorage.reference_targets
        create_reference_target = ReferenceOwnerStorage.create_reference_target
        close_reference_targets = ReferenceOwnerStorage.close_reference_targets
        reference_in_use = ReferenceOwnerStorage.reference_in_use
        lock_reference_generation = ReferenceOwnerStorage.lock_reference_generation
        reference_protection = ReferenceOwnerStorage.reference_protection
        add_reference_protection = ReferenceOwnerStorage.add_reference_protection
        update_reference_protection = ReferenceOwnerStorage.update_reference_protection
        reference_decisions = ReferenceOwnerStorage.reference_decisions
        add_reference_decision = ReferenceOwnerStorage.add_reference_decision
        reference_candidates = ReferenceOwnerStorage.reference_candidates
        pending_references = ReferenceOwnerStorage.pending_references
        reference_attempt = ReferenceOwnerStorage.reference_attempt
        record_reference_attempt = ReferenceOwnerStorage.record_reference_attempt

    async def cards(self, org: UUID, key: str | None = None, lock: bool = False) -> tuple[CardCoreEntity, ...]:
        rows = await self._fetch(
            "SELECT organization_id,id,public_key,creator_id,title,body,revision,created_at,updated_at FROM cards"
            " WHERE organization_id=$1 AND ($2::text IS NULL OR public_key=$2) ORDER BY public_key"
            + (" FOR UPDATE" if lock else ""),
            (org, key),
        )
        return tuple(CardCoreEntity(**row) for row in rows)

    async def change(self, card: CardCoreEntity, actor: UUID, operation: str) -> None:
        """Keep local versions monotone under the per-card lock even in the second database."""
        org, key = card.organization_id, card.id
        moment = await self._fetchval(
            "SELECT greatest(clock_timestamp(),max(valid_from_at)+interval '1 microsecond')"
            " FROM cards_versions WHERE organization_id=$1 AND id=$2", (org, key),
        )
        if operation == "create":
            await self._execute(
                "INSERT INTO cards (organization_id,id,creator_id,public_key,title,body,revision,created_at,updated_at)"
                " VALUES($1,$2,$3,$4,$5,$6,1,$7,$7)",
                (org, key, actor, card.public_key, card.title, card.body, moment),
            )
        else:
            await self._execute(
                "UPDATE cards_versions SET valid_to_at=$3,closed_by=$4,closed_operation=$5"
                " WHERE organization_id=$1 AND id=$2 AND valid_to_at IS NULL",
                (org, key, moment, actor, operation),
            )
            if operation == "remove":
                await self._execute("DELETE FROM cards WHERE organization_id=$1 AND id=$2", (org, key))
                return
            await self._execute(
                "UPDATE cards SET title=$3,body=$4,revision=revision+1,updated_at=$5 WHERE organization_id=$1 AND id=$2",
                (org, key, card.title, card.body, moment),
            )
        await self._execute(
            "INSERT INTO cards_versions (organization_id,id,creator_id,public_key,title,body,revision,created_at,updated_at,"
            " valid_from_at,valid_to_at,author_id,operation)"
            " SELECT organization_id,id,creator_id,public_key,title,body,revision,created_at,updated_at,$3,NULL,$4,$5"
            " FROM cards WHERE organization_id=$1 AND id=$2",
            (org, key, moment, actor, operation),
        )
