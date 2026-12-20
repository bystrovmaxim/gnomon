"""Shared typed contract for the private delivery socket."""

from typing import Literal

from pydantic import Field

from aoa.action_machine.model import BaseResult


class TargetResult(BaseResult):
    status: Literal["ready", "offline", "ended", "incompatible", "revoked"] = Field(
        description="Current eligibility for this attempt"
    )
    endpoint: str | None = Field(default=None, description="Trusted internal recipient address")
    token: str | None = Field(default=None, description="Single recipient delivery credential", repr=False)
    release: str | None = Field(default=None, description="Current receiver release")
