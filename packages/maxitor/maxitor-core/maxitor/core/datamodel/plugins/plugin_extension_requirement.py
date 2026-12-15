# packages/maxitor/maxitor-core/maxitor/core/datamodel/plugins/plugin_extension_requirement.py
"""A version can require an extension before that extension is installed."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.plugins.entities import PluginVersionCoreEntity


@entity(description="One required extension and range from a plugin version.", domain=PluginsDomain)
class PluginExtensionRequirementCoreEntity(BaseCoreEntity):
    """An extension name is independent of the local activation registry."""

    id: UUID = Field(description="Stable requirement identity.")
    plugin_version: Annotated[
        AssociationOne[PluginVersionCoreEntity],
        Inverse(field_name="extension_requirements"),
    ] = Field(description="Plugin version that declares this requirement.")
    extension_key: str = Field(description="Extension identifier from the plugin passport.")
    version_range: str = Field(description="Accepted versions exactly as declared.")
    created_at: datetime = Field(description="Time of marketplace acceptance.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
