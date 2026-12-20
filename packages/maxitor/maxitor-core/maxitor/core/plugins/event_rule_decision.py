"""A single declaration checked against the actual selected provider."""

from dataclasses import dataclass
from uuid import UUID

from maxitor.core.plugins.event_match import EventMatch


@dataclass(frozen=True)
class EventRuleDecision:
    """Only compatible, unrevoked matches may enter a selection delta."""

    subscriber: UUID
    release: str
    writer: str
    ordinal: int
    receiver: str
    provider_release: str
    digest: str
    reason: str
    detail: str
    matches: tuple[EventMatch, ...]
    revoked: tuple[EventMatch, ...]
    subscriber_key: str
    declaration: str
