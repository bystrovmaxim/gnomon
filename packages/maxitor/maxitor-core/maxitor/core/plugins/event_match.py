"""One valid input and any existing coverage for it."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from maxitor.core.plugins.event_scope import EventScope


@dataclass(frozen=True)
class EventMatch(EventScope):
    """A prospective match has no committed period identity or start."""

    period_id: UUID | None
    started_at: datetime | None

    @property
    def scope(self) -> EventScope:
        return EventScope(self.subscriber, self.provider, self.event_name, self.channel, self.level, self.full_input)
