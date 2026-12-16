"""Attribution for a successful draft edit, read under the organization's change lock."""

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_notes.notes_domain import NotesDomain


@entity(description="The note, its item and the member editing it", domain=NotesDomain)
class NoteEditCoreEntity(BaseCoreEntity):
    item_id: str = Field(description="Item containing the note")
    item_title: str = Field(description="Item title at the edit")
    note_id: str = Field(description="Stable note id across drafts and publications")
    editor_id: str = Field(description="Account editing the draft")
    editor_name: str = Field(description="Member name at the edit, empty if unavailable")
