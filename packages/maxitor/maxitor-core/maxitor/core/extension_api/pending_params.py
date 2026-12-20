"""Shared typed contract for the private delivery socket."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from aoa.action_machine.model import BaseParams


class PendingParams(BaseParams):
    organization: UUID = Field(description="Verified organization")
    subscriber: str = Field(description="Installation to update")
    since: AwareDatetime | None = Field(default=None, description="Start of the current continuous installation")
    rules: tuple[str, ...] = Field(description="Reviewed receiver declarations for the target")
    grant: UUID | None = Field(default=None, description="Renewed organization journal lineage")
    journal: bool = Field(default=False, description="Target is an approved journal")
    writers: tuple[str, ...] = Field(default=(), description="Restrict inspection to these sources, or all on replacement")
    optional_writers: tuple[str, ...] = Field(default=(), description="Writers declared optional in the proposed release")
    periods: tuple[UUID, ...] = Field(default=(), description="Original optional identities retained by the proposal")
