"""One current card. Its identity is also its source lifetime."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity

from .card_domain import CardDomain


@entity(description="One versioned card in a private example plugin", domain=CardDomain)
class CardCoreEntity(BaseCoreEntity):
    organization_id: UUID = Field(description="Organization that owns this card")
    id: UUID = Field(description="Identity for this lifetime only")
    public_key: str = Field(description="Case-sensitive key")
    creator_id: UUID = Field(description="Verified author account")
    title: str = Field(description="Visible name")
    body: str = Field(description="Local text")
    revision: int = Field(description="Number of committed changes")
    created_at: datetime = Field(description="First saved at")
    updated_at: datetime | None = Field(description="Time of last change")
