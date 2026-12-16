"""Shared typed contract for the private delivery socket."""

from pydantic import Field

from aoa.action_machine.model import BaseResult


class PendingResult(BaseResult):
    blocked: dict[str, int] = Field(description="Incompatible event names and counts only")
