"""One explicit name in the event contract."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity


@entity(description="One explicit name in the event contract.", domain=PluginsDomain)
class PluginEventNameCoreEntity(BaseCoreEntity):
    """One explicit name in the event contract."""

    id: UUID = Field(description="Stable record identity.")
    plugin_event_subscription: Annotated[
        AssociationOne[PluginEventSubscriptionCoreEntity], Inverse(field_name="names")
    ] = Field(description="Owner from plugin_event_subscriptions.")
    name: str = Field(description="Selected event name.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
