"""Shared typed contract for the private delivery socket."""

from typing import Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from aoa.action_machine.model import BaseParams


class EndPeriodParams(BaseParams):
    organization: UUID = Field(description="Verified organization")
    subscriber: str = Field(min_length=1, description="Subscriber whose authority changed")
    since: AwareDatetime | None = Field(default=None, description="Beginning of the retired installation period")
    grant: UUID | None = Field(default=None, description="Grant lineage of the ended journal")
    periods: tuple[UUID, ...] = Field(default=(), description="Exact optional coverage identities revoked by the core")

    @model_validator(mode="after")
    def one_scope(self) -> Self:
        if self.periods:
            if self.since is not None or self.grant is not None or len(self.periods) != len(set(self.periods)):
                raise ValueError("expected distinct revoked periods without an installation or journal closure")
        elif self.since is None:
            raise ValueError("a subscriber or journal closure requires the installation start")
        return self
