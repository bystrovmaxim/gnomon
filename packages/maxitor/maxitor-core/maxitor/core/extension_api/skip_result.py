"""Shared typed contract for the private delivery socket."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model import BaseResult


class SkipResult(BaseResult):
    skipped: bool = Field(description="Whether this administrator committed the exact decision")
    fact_id: UUID | None = Field(default=None, description="Permanent identity of the compliance fact")
