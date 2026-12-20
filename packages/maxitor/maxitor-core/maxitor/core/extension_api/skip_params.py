"""Shared typed contract for the private delivery socket."""

from uuid import UUID

from maxitor.core.extension_api.events import Installation
from pydantic import UUID7, Field

from aoa.action_machine.model import BaseParams


class SkipParams(BaseParams):
    organization: UUID = Field(description="Verified organization")
    subscriber: str = Field(description="Exact recipient")
    actor: UUID = Field(description="Verified administrator")
    position: int = Field(ge=1, le=2**63 - 1, description="Displayed failing position")
    event_id: UUID7 = Field(description="Original event")
    allow_repeat: bool = Field(
        default=True, description="Permit the private recovery of a committed decision after a lost reply"
    )
    repeat_only: bool = Field(default=False, description="Look up a prior decision without resolving any position")
    expected_period: UUID | None = Field(
        default=None, description="Exact optional period verified under the core guard"
    )
    journal: Installation | None = Field(
        default=None, description="Current journal approval resolved by the private host"
    )
