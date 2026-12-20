"""The public target contract of an immutable plugin release."""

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


@entity(description="A public reference target declared by one reviewed release.", domain=PluginsDomain)
class PluginReferenceTargetCoreEntity(BaseCoreEntity):
    """The owner publishes each target type once per release."""

    id: UUID = Field(description="Stable declaration identity.")
    plugin_version: Annotated[
        AssociationOne[PluginVersionCoreEntity], Inverse(field_name="reference_targets")
    ] = Field(description="Owner release declaring the public type.")
    target_type: str = Field(description="Public type of the protected object.")
    contract_version: int = Field(description="Version of the reference declaration contract.")
    created_at: datetime = Field(description="Time of marketplace acceptance.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
