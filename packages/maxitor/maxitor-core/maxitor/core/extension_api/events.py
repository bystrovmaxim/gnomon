"""The only input an approved events-accept binding may receive from the core."""

from collections.abc import Awaitable, Callable

from pydantic import UUID7, Field

from aoa.action_machine.model import BaseParams, BaseResult


class IntakeParams(BaseParams):
    """Verified identities and a canonical fact, or a refusal with no event content."""

    id: UUID7 = Field(description="Immutable event identity")
    writer: str = Field(description="Authenticated plugin or core")
    release: str = Field(description="Exact verified writer release")
    record: str | None = Field(description="Sanitized record, absent on refusal", repr=False)
    reason: str | None = Field(description="Stable refusal code, absent on success")


class IntakeResult(BaseResult):
    id: UUID7 = Field(description="Committed event identity")
    reason: str | None = Field(description="Original refusal, absent on acceptance")


type Intake = Callable[[IntakeParams], Awaitable[IntakeResult]]
