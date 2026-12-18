# packages/maxitor/maxitor-core/maxitor/core/datamodel/plugins/plugin_optional_dependency_core_entity.py
"""A release owns a declaration even when no such provider is installed."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionCoreEntity


@entity(description="An optional plugin declared by one reviewed release.", domain=PluginsDomain)
class PluginOptionalDependencyCoreEntity(BaseCoreEntity):
    """Only the declaring release is a local reference."""

    id: UUID = Field(description="Stable declaration identity.")
    plugin_version: Annotated[
        AssociationOne[PluginVersionCoreEntity],
        Inverse(field_name="optional_dependencies"),
    ] = Field(description="Consumer release that owns the declaration.")
    passport_id: str = Field(description="Expected provider passport identity.")
    provider_name: str = Field(description="Expected short name for navigation and API calls.")
    version_range: str = Field(description="Accepted versions exactly as declared.")
    created_at: datetime = Field(description="Time of marketplace acceptance.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
