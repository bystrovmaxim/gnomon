"""The organization and installation submitted to the private inspection socket."""

from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model import BaseSchema


class RemovalScopeRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization: UUID = Field(description="Organization under review")
    installation: UUID = Field(description="Stable installation identity")
    release: UUID = Field(description="Currently selected release")
    operation_id: UUID = Field(description="Correlation identity for this observation")
    accepted: bool = Field(default=False, description="Reconcile a frozen removal instead of preparing a review")
    participants: tuple[UUID, ...] = Field(default=(), description="Affected installation IDs in this organization")
    expected_epochs: tuple[tuple[UUID, int], ...] = Field(default=(), description="Admissions acquired for this operation")
    guard_pid: int | None = Field(default=None, gt=0, description="Dedicated registry backend for final inspection")
