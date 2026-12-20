"""Typed messages at the host boundary. Only the core chooses the source and recipients."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from uuid import UUID

from pydantic import UUID7, BaseModel, ConfigDict, Field

from aoa.action_machine.model import BaseParams, BaseResult

OPTIONAL_EVENTS_RANGE = ">=1.5,<2"
OPTIONAL_EVENTS_CORE_RANGE = ">=4.26,<5"


class EventCoverage(BaseModel):
    """The active basis for one concrete input within this installation pair."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    id: UUID
    started_at: datetime
    event_name: str
    channel: str
    level: str
    full_input: bool
    ordinals: tuple[int, ...] = Field(min_length=1)


class Installation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    key: str
    installation: UUID
    release: str
    since: datetime
    generation: UUID | None = None
    granted: datetime | None = None
    required_since: datetime | None = None
    coverage: tuple[EventCoverage, ...] = ()


class EnabledParams(BaseParams):
    organization: UUID = Field(description="Organization from the authenticated submission")
    writer: str = Field(description="Verified writer")


class EnabledResult(BaseResult):
    organization: UUID = Field(description="Canonical organization identity")
    address: str = Field(description="Verified organization address")
    source: Installation | None = Field(description="Enabled plugin writer, absent for core or disabled")
    candidates: tuple[Installation, ...] = Field(description="Distinct direct subscribers to this writer")
    journal: Installation | None = Field(description="Separately approved journal, absent on denial")


class VersionParams(BaseParams):
    owner: str = Field(description="One eligible participant")
    release: str = Field(description="Exact current release identity")
    writer: str = Field(description="Authenticated source")
    event: str = Field(description="Event type to check")
    channel: str = Field(description="Observed channel")
    level: str = Field(description="Observed level")


class VersionResult(BaseResult):
    owner: str = Field(description="Reviewed owner")
    release: str = Field(description="Reviewed release")
    rules: tuple[str, ...] = Field(description="Canonical scoped subscriptions and receiver schemas")
    ordinals: tuple[int, ...] = Field(default=(), description="Reviewed ordinal of each returned rule, in order")
    payload: str | None = Field(description="Reviewed payload for the requested source event")
    offered: bool = Field(description="An exact offer exists for this event and pair")
    capture: bool = Field(description="This release has a reviewed organization capture catalog")


class Routing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: EnabledResult
    source: VersionResult
    releases: tuple[VersionResult, ...]


class IntakeParams(BaseParams):
    """Verified identities and a canonical fact, or a refusal with no event content."""

    id: UUID7 = Field(description="Immutable event identity")
    writer: str = Field(description="Authenticated plugin or core")
    release: str = Field(description="Exact verified writer release")
    record: str | None = Field(description="Sanitized record, absent on refusal", repr=False)
    reason: str | None = Field(description="Stable refusal code, absent on success")
    routing: Routing | None = Field(
        default=None, description="Scoped private reads under the organization guard", repr=False
    )


class IntakeResult(BaseResult):
    id: UUID7 = Field(description="Committed event identity")
    reason: str | None = Field(description="Original refusal, absent on acceptance")


class InspectParams(BaseParams):
    writer: str = Field(description="Verified writer")
    release: str = Field(description="Authenticated release")
    ids: tuple[UUID7, ...] = Field(description="Batch identities in request order")


class InspectResult(BaseResult):
    receipts: tuple[IntakeResult, ...] = Field(description="Already recorded decisions")
    limited: bool = Field(description="Refuse the entire batch before any new decisions")
    pending: tuple[IntakeParams, ...] = Field(
        default=(), description="Committed records awaiting startup recovery", repr=False
    )


type Intake = Callable[[IntakeParams], Awaitable[IntakeResult]]
type Inspect = Callable[[InspectParams], Awaitable[InspectResult]]
