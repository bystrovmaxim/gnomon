"""Immutable facts passed between the aspects of one locked publication."""

from dataclasses import dataclass
from uuid import UUID

from maxitor_notes.entities.note_change_entity import NoteChangeCoreEntity
from maxitor_notes.entities.note_entity import NoteCoreEntity


@dataclass(frozen=True)
class NoteRevisionPlan:
    owner: UUID
    moment: str
    person: str
    number: int = 0
    live: tuple[NoteCoreEntity, ...] = ()
    prior: tuple[NoteCoreEntity, ...] = ()
    changes: tuple[NoteChangeCoreEntity, ...] = ()
    applying: tuple[NoteChangeCoreEntity, ...] = ()
    removed: tuple[str, ...] = ()
