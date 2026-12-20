"""A permitted use resolves against the owner's selected release in each organization."""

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


@entity(description="A protected reference use declared by one reviewed release.", domain=PluginsDomain)
class PluginReferenceUseCoreEntity(BaseCoreEntity):
    """The consumer names a direct owner even when the owner is absent."""

    id: UUID = Field(description="Stable declaration identity.")
    plugin_version: Annotated[
        AssociationOne[PluginVersionCoreEntity], Inverse(field_name="reference_uses")
    ] = Field(description="Consumer release declaring the use.")
    owner_passport_id: str = Field(description="Full passport identity of the expected owner.")
    target_type: str = Field(description="Public type of the protected object.")
    source_type: str = Field(description="Consumer type that holds the reference.")
    relation: str = Field(description="Named relationship from the source to the target.")
    contract_version: int = Field(description="Version of the reference declaration contract.")
    created_at: datetime = Field(description="Time of marketplace acceptance.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
