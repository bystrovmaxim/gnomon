"""Shared typed contract for the private delivery socket."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.model import BaseParams


class EndPeriodParams(BaseParams):
    organization: UUID = Field(description="Verified organization")
    subscriber: str = Field(description="Installation that ended")
    since: datetime = Field(description="Beginning of the retired period")
    grant: UUID | None = Field(default=None, description="Grant lineage of the ended journal")
