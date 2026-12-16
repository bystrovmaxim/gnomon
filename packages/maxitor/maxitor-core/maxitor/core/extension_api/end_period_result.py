"""Shared typed contract for the private delivery socket."""

from pydantic import Field

from aoa.action_machine.model import BaseResult


class EndPeriodResult(BaseResult):
    resolved: int = Field(description="Number of positions closed")
