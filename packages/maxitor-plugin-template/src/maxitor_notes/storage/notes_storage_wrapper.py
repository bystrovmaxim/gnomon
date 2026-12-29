"""The same Notes connection for nested SDK and publication actions, without transaction control."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, cast
from uuid import UUID

from maxitor_plugin_sdk.events.event_receipt_mark_core_entity import EventReceiptMarkCoreEntity
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.history import Version
from maxitor_plugin_sdk.references import OWNER_ENTITIES, ReferenceOwnerStorageWrapper

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql import SqlStorageWrapper
from maxitor_notes.entities.accepted_invitation_count import AcceptedInvitationCountCoreEntity
from maxitor_notes.entities.item_entry_entity import ItemEntryCoreEntity
from maxitor_notes.entities.milestone_card_entity import MilestoneCardCoreEntity
from maxitor_notes.entities.milestone_entity import MilestoneCoreEntity
from maxitor_notes.entities.note_author_entity import NoteAuthorCoreEntity
from maxitor_notes.entities.note_change_entity import NoteChangeCoreEntity
from maxitor_notes.entities.note_conflict_entity import NoteConflictCoreEntity
from maxitor_notes.entities.note_edit_entity import NoteEditCoreEntity
from maxitor_notes.entities.note_entity import NoteCoreEntity
from maxitor_notes.entities.revision_entity import RevisionCoreEntity

if TYPE_CHECKING:
    from maxitor_notes.storage.notes_storage import NotesStorage

NOTES_ENTITIES = (
    AcceptedInvitationCountCoreEntity, HandledEventCoreEntity, EventReceiptMarkCoreEntity, ItemEntryCoreEntity,
    NoteCoreEntity, NoteEditCoreEntity, NoteAuthorCoreEntity, RevisionCoreEntity, NoteChangeCoreEntity,
    NoteConflictCoreEntity, MilestoneCoreEntity, MilestoneCardCoreEntity, *OWNER_ENTITIES,
)


@meta(description="The Notes connection bound to a parent transaction")
@entities(*NOTES_ENTITIES)
class NotesStorageWrapper(SqlStorageWrapper):
    """What a nested action receives: the storage's reads and writes, without control of the transaction."""

    lock_write_selection = ReferenceOwnerStorageWrapper.lock_write_selection
    reference_admission = ReferenceOwnerStorageWrapper.reference_admission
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

    async def lock_mark(self, organization: UUID) -> EventReceiptMarkCoreEntity:
        return await self._storage().lock_mark(organization)

    async def advance(self, mark: EventReceiptMarkCoreEntity) -> None:
        await self._storage().advance(mark)

    async def receipts(self, organization: UUID, key: UUID, position: int) -> list[HandledEventCoreEntity]:
        return await self._storage().receipts(organization, key, position)

    async def claim(self, item: HandledEventCoreEntity) -> None:
        await self._storage().claim(item)

    async def count_invitation(self, organization: UUID) -> None:
        await self._storage().count_invitation(organization)

    async def lock_publication_clock(self, organization_id: str) -> RevisionCoreEntity:
        return await self._storage().lock_publication_clock(organization_id)

    async def published_reference_targets(self, organization_id: UUID) -> tuple[NoteCoreEntity, ...]:
        return await self._storage().published_reference_targets(organization_id)

    async def published_target(self, organization_id: UUID, note_id: UUID) -> NoteCoreEntity | None:
        return await self._storage().published_target(organization_id, note_id)

    async def latest_revision(self, organization_id: str, item_id: str) -> RevisionCoreEntity | None:
        return await self._storage().latest_revision(organization_id, item_id)

    async def numbered_revision(self, organization_id: str, item_id: str, number: int) -> RevisionCoreEntity | None:
        return await self._storage().numbered_revision(organization_id, item_id, number)

    async def draft_changes(self, organization_id: str, item_id: str, person_id: str) -> list[NoteChangeCoreEntity]:
        return await self._storage().draft_changes(organization_id, item_id, person_id)

    async def current_notes(self, organization_id: str, item_id: str) -> tuple[NoteCoreEntity, ...]:
        return await self._storage().current_notes(organization_id, item_id)

    async def prior_notes(self, organization_id: str, item_id: str, note_ids: tuple[str, ...]) -> tuple[NoteCoreEntity, ...]:
        return await self._storage().prior_notes(organization_id, item_id, note_ids)

    async def discard_change(self, organization_id: str, person_id: str, note_id: str, changed_at: datetime, editor_id: str, operation: str) -> None:
        await self._storage().discard_change(organization_id, person_id, note_id, changed_at, editor_id, operation)

    async def remove_note(self, organization_id: str, note_id: str, changed_at: datetime, publisher_id: str, operation: str) -> None:
        await self._storage().remove_note(organization_id, note_id, changed_at, publisher_id, operation)

    async def replace_note(self, organization_id: str, note_id: str, body: str, changed_at: datetime, publisher_id: str, operation: str) -> None:
        await self._storage().replace_note(organization_id, note_id, body, changed_at, publisher_id, operation)

    async def insert_note(self, organization_id: str, item_id: str, note_id: str, writer_id: str, body: str, changed_at: datetime, publisher_id: str, operation: str, created_at: datetime | None = None) -> None:
        await self._storage().insert_note(organization_id, item_id, note_id, writer_id, body, changed_at, publisher_id, operation, created_at)

    async def write_revision(self, organization_id: str, item_id: str, number: int, title: str, comment: str, release: str | None, changed_at: datetime, publisher_id: str, operation: str, back_revision: int | None = None) -> None:
        await self._storage().write_revision(organization_id, item_id, number, title, comment, release, changed_at, publisher_id, operation, back_revision)

    def _storage(self) -> NotesStorage:
        """The storage this wrapper stands for."""
        return cast("NotesStorage", self._connection_manager)

    async def organization_of(self, code: str, user_id: str) -> str | None:
        """Pass on the wrapped storage's membership check."""
        return await self._storage().organization_of(code, user_id)

    async def item_of(self, organization_id: str, item_id: str) -> bool:
        """Pass on the wrapped storage's check of an item."""
        return await self._storage().item_of(organization_id, item_id)

    async def add_item(self, organization_id: str, title: str, author_id: str, operation: str) -> tuple[str, str]:
        """Pass on the wrapped storage's adding of an item."""
        return await self._storage().add_item(organization_id, title, author_id, operation)

    async def rename_item(self, organization_id: str, item_id: str, title: str, base_moment: str, editor_id: str, operation: str) -> tuple[str, str, bool]:
        """Pass on the wrapped storage's renaming of an item."""
        return await self._storage().rename_item(organization_id, item_id, title, base_moment, editor_id, operation)

    async def items_at(self, organization_id: str, moment: str | None, limit: int, after: str | None) -> list[ItemEntryCoreEntity]:
        """Pass on the wrapped storage's read of the items."""
        return await self._storage().items_at(organization_id, moment, limit, after)

    async def add_note_change(self, organization_id: str, item_id: str, person_id: str, body: str, operation: str) -> str:
        """Pass on the wrapped storage's adding of a change to the draft."""
        return await self._storage().add_note_change(organization_id, item_id, person_id, body, operation)

    async def edit_note(
        self,
        organization_id: str,
        item_id: str,
        note_id: str,
        body: str,
        base_body: str | None,
        base_revision: int | None,
        editor_id: str,
        operation: str,
    ) -> tuple[str, NoteEditCoreEntity | None]:
        """Pass on the wrapped storage's edit."""
        return await self._storage().edit_note(organization_id, item_id, note_id, body, base_body, base_revision, editor_id, operation)

    async def delete_note(
        self,
        organization_id: str,
        item_id: str,
        note_id: str,
        base_revision: int | None,
        editor_id: str,
        operation: str,
    ) -> tuple[str, bool]:
        """Pass on the wrapped storage's deletion."""
        return await self._storage().delete_note(organization_id, item_id, note_id, base_revision, editor_id, operation)

    async def revert_note_change(self, organization_id: str, note_id: str, person_id: str, operation: str) -> tuple[str, bool]:
        """Pass on the wrapped storage's revert."""
        return await self._storage().revert_note_change(organization_id, note_id, person_id, operation)

    async def notes_of_item(self, organization_id: str, item_id: str, moment: str | None, writer_id: str | None) -> list[NoteCoreEntity]:
        """Pass on the wrapped storage's read of an item's notes."""
        return await self._storage().notes_of_item(organization_id, item_id, moment, writer_id)

    async def published_notes(self, organization_id: str, item_id: str, moment: str | None) -> tuple[RevisionCoreEntity | None, list[NoteCoreEntity]]:
        """Pass on the wrapped storage's read of the published notes."""
        return await self._storage().published_notes(organization_id, item_id, moment)

    async def draft(self, organization_id: str, item_id: str, person_id: str, moment: str | None) -> tuple[RevisionCoreEntity | None, list[NoteChangeCoreEntity]]:
        """Pass on the wrapped storage's read of the draft."""
        return await self._storage().draft(organization_id, item_id, person_id, moment)

    async def note_versions_between(self, organization_id: str, item_id: str, start: str, end: str, writer_id: str | None) -> tuple[str, list[Version]]:
        """Pass on the wrapped storage's read over a stretch."""
        return await self._storage().note_versions_between(organization_id, item_id, start, end, writer_id)

    async def draft_versions_between(self, organization_id: str, item_id: str, person_id: str, start: str, end: str) -> tuple[str, list[Version]]:
        """Pass on the wrapped storage's read of a draft over a stretch."""
        return await self._storage().draft_versions_between(organization_id, item_id, person_id, start, end)

    async def milestones(self, organization_id: str, item_id: str, start: str, end: str) -> list[MilestoneCoreEntity]:
        """Pass on the wrapped storage's milestones."""
        return await self._storage().milestones(organization_id, item_id, start, end)

    async def milestone_card(self, organization_id: str, item_id: str, milestone_id: str, moment: str | None) -> MilestoneCardCoreEntity:
        """Pass on the wrapped storage's milestone card."""
        return await self._storage().milestone_card(organization_id, item_id, milestone_id, moment)

    async def note_authors(self, organization_id: str, item_id: str, moment: str | None, limit: int, after: str | None) -> list[NoteAuthorCoreEntity]:
        """Pass on the wrapped storage's read of an item's writers."""
        return await self._storage().note_authors(organization_id, item_id, moment, limit, after)

    @classmethod
    def get_wrapper_class(cls) -> type[NotesStorageWrapper]:
        """Deeper nesting receives the same wrapper."""
        return cls
