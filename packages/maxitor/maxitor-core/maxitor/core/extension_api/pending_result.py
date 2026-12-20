"""Shared typed contract for the private delivery socket."""

from pydantic import Field

from aoa.action_machine.model import BaseResult


class PendingResult(BaseResult):
    blocked: dict[str, int] = Field(description="Incompatible event names and counts only")
    by_writer: dict[str, int] = Field(default_factory=dict, description="Distinct affected positions by source")
    in_flight: dict[str, int] = Field(default_factory=dict, description="Outstanding subset of the affected positions")
    reasons: dict[str, str] = Field(default_factory=dict, description="Safe blocking reason by source")
    boundary: int = Field(default=0, ge=0, description="Append boundary bound to this inspection")
    digest: str = Field(default="", repr=False, description="Private comparison of affected positions and original periods")
