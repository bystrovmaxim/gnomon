"""One typed organization event per plugin version."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, CompositeMany, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_event_offer import PluginEventOfferCoreEntity
    from maxitor.core.plugins.entities import PluginVersionCoreEntity


@entity(description="One typed organization event per plugin version.", domain=PluginsDomain)
class PluginEventTypeCoreEntity(BaseCoreEntity):
    """One typed organization event per plugin version."""

    id: UUID = Field(description="Stable record identity.")
    plugin_version: Annotated[AssociationOne[PluginVersionCoreEntity], Inverse(field_name="event_types")] = Field(
        description="Release in plugin_version that owns this declaration."
    )
    name: str = Field(description="Event name unique within its writer.")
    payload_schema: str = Field(description="Canonical JSON contract of the serialized payload.")
    schema_digest: str = Field(description="SHA-256 of the canonical payload contract.")
    offers: Annotated[CompositeMany[PluginEventOfferCoreEntity], Inverse(field_name="plugin_event_type")] = Field(
        description="Declared offers."
    )
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
