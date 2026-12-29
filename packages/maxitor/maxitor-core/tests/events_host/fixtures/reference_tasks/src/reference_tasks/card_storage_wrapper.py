"""The same session at every nesting level. Only the outer action may commit."""

from typing import TYPE_CHECKING, cast
from uuid import UUID

from maxitor_plugin_sdk.references import (
    CONSUMER_ENTITIES,
    OWNER_ENTITIES,
    ReferenceConsumerStorageWrapper,
    ReferenceOwnerStorageWrapper,
)

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper

from .card_core_entity import CardCoreEntity
from .passport import DECLARED

if TYPE_CHECKING:
    from .card_storage import CardStorage

ENTITIES = tuple(dict.fromkeys((CardCoreEntity, *CONSUMER_ENTITIES, *(OWNER_ENTITIES if DECLARED.targets else ()))))


@meta(description="Consumer and owner methods on the parent card transaction")
@entities(*ENTITIES)
class CardStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["CardStorageWrapper"]:
        return cls

    create_reference_source = ReferenceConsumerStorageWrapper.create_reference_source
    create_reference_slot = ReferenceConsumerStorageWrapper.create_reference_slot
    reference_source = ReferenceConsumerStorageWrapper.reference_source
    close_reference_source = ReferenceConsumerStorageWrapper.close_reference_source
    reference_slots = ReferenceConsumerStorageWrapper.reference_slots
    advance_reference_slot = ReferenceConsumerStorageWrapper.advance_reference_slot
    reference_attachment = ReferenceConsumerStorageWrapper.reference_attachment
    propose_reference_attachment = ReferenceConsumerStorageWrapper.propose_reference_attachment
    change_reference_attachment = ReferenceConsumerStorageWrapper.change_reference_attachment
    reference_operations = ReferenceConsumerStorageWrapper.reference_operations
    add_reference_operation = ReferenceConsumerStorageWrapper.add_reference_operation
    finish_reference_operation = ReferenceConsumerStorageWrapper.finish_reference_operation
    add_reference_step = ReferenceConsumerStorageWrapper.add_reference_step
    reference_steps = ReferenceConsumerStorageWrapper.reference_steps
    due_reference_steps = ReferenceConsumerStorageWrapper.due_reference_steps
    claim_reference_step = ReferenceConsumerStorageWrapper.claim_reference_step
    acknowledge_reference_step = ReferenceConsumerStorageWrapper.acknowledge_reference_step
    schedule_reference_retry = ReferenceConsumerStorageWrapper.schedule_reference_retry
    visible_reference_attachment = ReferenceConsumerStorageWrapper.visible_reference_attachment
    recovery_selections = ReferenceConsumerStorageWrapper.recovery_selections
    lock_write_selection = ReferenceConsumerStorageWrapper.lock_write_selection
    reference_admission = ReferenceConsumerStorageWrapper.reference_admission

    if DECLARED.targets:
        reference_target = ReferenceOwnerStorageWrapper.reference_target
        reference_targets = ReferenceOwnerStorageWrapper.reference_targets
        create_reference_target = ReferenceOwnerStorageWrapper.create_reference_target
        close_reference_targets = ReferenceOwnerStorageWrapper.close_reference_targets
        reference_in_use = ReferenceOwnerStorageWrapper.reference_in_use
        lock_reference_generation = ReferenceOwnerStorageWrapper.lock_reference_generation
        reference_protection = ReferenceOwnerStorageWrapper.reference_protection
        add_reference_protection = ReferenceOwnerStorageWrapper.add_reference_protection
        update_reference_protection = ReferenceOwnerStorageWrapper.update_reference_protection
        reference_decisions = ReferenceOwnerStorageWrapper.reference_decisions
        add_reference_decision = ReferenceOwnerStorageWrapper.add_reference_decision
        reference_candidates = ReferenceOwnerStorageWrapper.reference_candidates

    async def cards(self, org: UUID, key: str | None = None, lock: bool = False) -> tuple[CardCoreEntity, ...]:
        return await cast("CardStorage", self._connection_manager).cards(org, key, lock)

    async def change(self, card: CardCoreEntity, actor: UUID, operation: str) -> None:
        await cast("CardStorage", self._connection_manager).change(card, actor, operation)
