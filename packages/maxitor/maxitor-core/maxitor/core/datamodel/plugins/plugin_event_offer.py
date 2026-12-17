"""One explicit offer in the event contract."""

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
    from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity


@entity(description="One explicit offer in the event contract.", domain=PluginsDomain)
class PluginEventOfferCoreEntity(BaseCoreEntity):
    """One explicit offer in the event contract."""

    id: UUID = Field(description="Stable record identity.")
    plugin_event_type: Annotated[AssociationOne[PluginEventTypeCoreEntity], Inverse(field_name="offers")] = Field(
        description="Owner from plugin_event_types."
    )
    channel: Annotated[AssociationOne[ChannelEnumEntity], NoInverse()] = Field(
        description="Selected channel from channel_codes."
    )
    level: Annotated[AssociationOne[LevelEnumEntity], NoInverse()] = Field(
        description="Selected level from level_codes."
    )
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
