# packages/maxitor-plugin-template/src/maxitor_notes/events.py
"""The typed events of the domain ``notes``: every line its actions may write."""

from __future__ import annotations

from pydantic import Field

from aoa.action_machine.model.base_event import BaseEvent


class ItemAddedEvent(BaseEvent):
    """A member added an item."""

    item_id: str = Field(description="The item added")
    title: str = Field(description="Its title")


class ItemRenamedEvent(BaseEvent):
    """A member gave an item a new title."""

    item_id: str = Field(description="The item renamed")
    old_title: str = Field(description="The title it had")
    new_title: str = Field(description="The title it has now")


class NoteAddedEvent(BaseEvent):
    """A member added a note to a draft."""


class NoteEditedEvent(BaseEvent):
    """A member changed a note in a draft."""

    item_id: str = Field(description="The item containing the note")
    item_title: str = Field(description="The item title when the note changed")
    note_id: str = Field(description="The edited note")
    editor_id: str = Field(description="The account editing the note")
    editor_name: str = Field(description="The editor's name at the time of the edit")


class NoteDeletedEvent(BaseEvent):
    """A member removed a note in a draft."""


class NoteChangeRevertedEvent(BaseEvent):
    """A member discarded one draft change."""


class NotesPublishedEvent(BaseEvent):
    """A member published a new revision of an item's notes."""


class PublicationRolledBackEvent(BaseEvent):
    """A member restored a previous publication as a new revision."""
