"""Service counter. The subscriber retains no invitation or account data."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_notes.notes_domain import NotesDomain


@entity(description="Distinct invitation acceptances delivered to Notes", domain=NotesDomain)
class AcceptedInvitationCountCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable row id equal to the organization id")
    organization_id: UUID = Field(description="Organization owning the count")
    accepted_count: int = Field(description="Number of accepted invitations")
    created_at: datetime = Field(description="First acceptance")
    updated_at: datetime | None = Field(description="Last subsequent acceptance")
