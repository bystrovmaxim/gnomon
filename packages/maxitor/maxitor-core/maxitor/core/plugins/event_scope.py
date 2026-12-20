"""The immutable identity of a concrete optional event match within one organization."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity

from aoa.action_machine.domain import AssociationOne


@dataclass(frozen=True, order=True)
class EventScope:
    """Receiver paths and rule ordinals may change during continuous coverage."""

    subscriber: UUID
    provider: UUID
    event_name: str
    channel: str
    level: str
    full_input: bool

    @classmethod
    def from_period(cls, period: PluginEventPeriodCoreEntity) -> "EventScope":
        return cls(
            UUID(str(period.subscriber.id)),
            UUID(str(period.provider.id)),
            period.event_name,
            str(period.channel.id),
            str(period.level.id),
            period.full_input,
        )

    def period(self, organization: UUID, identity: UUID, at: datetime) -> PluginEventPeriodCoreEntity:
        """Map a new interval to the installation and dictionary links used in the registry."""
        return PluginEventPeriodCoreEntity(
            id=identity,
            organization_id=organization,
            subscriber=AssociationOne(id=str(self.subscriber)),
            provider=AssociationOne(id=str(self.provider)),
            channel=AssociationOne(id=self.channel),
            level=AssociationOne(id=self.level),
            event_name=self.event_name,
            full_input=self.full_input,
            started_at=at,
            ended_at=None,
            revoked_at=None,
            reconciled_at=None,
            created_at=at,
            updated_at=None,
        )
