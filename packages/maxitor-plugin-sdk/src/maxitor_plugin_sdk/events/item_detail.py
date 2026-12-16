"""The reviewed Notes title projection."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ItemDetail(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    item_id: UUID
    title: str = Field(min_length=1, max_length=200)
    old_title: str | None = Field(default=None, min_length=1, max_length=200)
