"""Scope is issued by the core only."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model import BaseParams


class InspectStatusParams(BaseParams):
    organization: UUID | None = Field(description="One organization or operator scope")
