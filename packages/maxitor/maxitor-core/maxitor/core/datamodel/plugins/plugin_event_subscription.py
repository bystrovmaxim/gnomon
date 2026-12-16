"""One ordinary event subscription of a release."""

from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any
from uuid import UUID

from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, CompositeMany, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_event_name import PluginEventNameCoreEntity
    from maxitor.core.plugins.entities import PluginVersionCoreEntity


@entity(description="One ordinary event subscription of a release.", domain=PluginsDomain)
class PluginEventSubscriptionCoreEntity(BaseCoreEntity):
    """One ordinary event subscription of a release."""

    id: UUID = Field(description="Stable record identity.")
    plugin_version: Annotated[AssociationOne[PluginVersionCoreEntity], Inverse(field_name="event_subscriptions")] = (
        Field(description="Release in plugin_version that owns this declaration.")
    )
    ordinal: int = Field(description="Zero-based position of the declaration.")
    writer_key: str = Field(description="Core or direct writer identity.")
    receiver: str = Field(description="Registered receiver path relative to the plugin API.")
    receiver_schema: str = Field(description="Canonical JSON of the receiver action, roles and envelope.")
    any_event: bool = Field(description="Accept current and future event names.")
    any_channel: bool = Field(description="Accept current and future channels.")
    any_level: bool = Field(description="Accept current and future levels.")
    names: Annotated[CompositeMany[PluginEventNameCoreEntity], Inverse(field_name="plugin_event_subscription")] = Field(
        description="Declared names."
    )
    channels: Annotated[AssociationMany[ChannelEnumEntity], NoInverse()] = Field(
        description="Selected channels. Empty for a wildcard."
    )
    levels: Annotated[AssociationMany[LevelEnumEntity], NoInverse()] = Field(
        description="Selected levels. Empty for a wildcard."
    )
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")

    def declaration(self) -> dict[str, Any]:
        return {"from": self.writer_key, "receiver": self.receiver,
                "schema": json.loads(self.receiver_schema)["envelope"],
                "events": "any" if self.any_event else [item.name for item in self.names.entities],
                "channels": "any" if self.any_channel else list(self.channels.ids),
                "levels": "any" if self.any_level else list(self.levels.ids)}
