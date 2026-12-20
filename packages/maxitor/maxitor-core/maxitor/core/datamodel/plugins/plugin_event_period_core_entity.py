"""One uninterrupted period of optional event coverage."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.organization_plugin_core_entity import OrganizationPluginCoreEntity


@entity(description="One uninterrupted period of optional event coverage.", domain=PluginsDomain)
class PluginEventPeriodCoreEntity(BaseCoreEntity):
    """Period identity survives changes to matching rule ordinals."""

    id: UUID = Field(description="Stable record identity.")
    organization_id: UUID = Field(description="Organization shared by both installations.")
    subscriber: Annotated[AssociationOne[OrganizationPluginCoreEntity], Inverse(field_name="periods_as_subscriber")] = Field(description="Installation receiving the event.")
    provider: Annotated[AssociationOne[OrganizationPluginCoreEntity], Inverse(field_name="periods_as_provider")] = Field(description="Installation publishing the event.")
    channel: Annotated[AssociationOne[ChannelEnumEntity], NoInverse()] = Field(description="Selected channel from channel_codes.")
    level: Annotated[AssociationOne[LevelEnumEntity], NoInverse()] = Field(description="Selected level from level_codes.")
    event_name: str = Field(description="Canonical local event name of the provider.")
    full_input: bool = Field(description="True for full input from an event-name wildcard, false for a named projection.")
    started_at: datetime = Field(description="Inclusive start of effective coverage.")
    ended_at: datetime | None = Field(description="Exclusive end. NULL while open.")
    revoked_at: datetime | None = Field(description="Core-confirmed loss at the end. NULL for ordinary changes.")
    reconciled_at: datetime | None = Field(description="Durable closure acknowledged. NULL before acknowledgement or without revocation.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
