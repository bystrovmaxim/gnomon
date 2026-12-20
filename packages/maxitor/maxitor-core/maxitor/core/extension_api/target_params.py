"""Shared typed contract for the private delivery socket."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict


class TargetParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    organization: UUID
    subscriber: str
    since: AwareDatetime
    grant: UUID | None
    writer: str
    event: str
    channel: str
    level: str
    kind: Literal["named", "any", "journal"]
    written_at: AwareDatetime
    optional_period_id: UUID | None = None
    receiver: str | None = None
    writer_release: str | None = None
    settlement: bool = False
