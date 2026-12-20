"""Shared typed contract for the private delivery socket."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model import BaseResult


class EndPeriodResult(BaseResult):
    resolved: int = Field(ge=0, description="Number of newly closed positions")
    periods: tuple[UUID, ...] = Field(default=(), description="Revoked scopes durably reconciled, including repeats")
