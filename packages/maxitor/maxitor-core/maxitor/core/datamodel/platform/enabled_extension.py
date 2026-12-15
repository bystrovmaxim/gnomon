# packages/maxitor/maxitor-core/maxitor/core/datamodel/platform/enabled_extension.py
"""The stable identity of a release successfully connected by the core."""

from datetime import datetime
from uuid import UUID

from maxitor.core.domains import PlatformDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="One installed release per extension identifier. All organizations share the same selection.", domain=PlatformDomain)
class EnabledExtensionCoreEntity(BaseCoreEntity):
    """One activated extension across the installation."""

    id: UUID = Field(description="Stable row identity assigned at first activation.")
    extension_key: str = Field(description="Stable ASCII identifier from the extension passport.")
    package_name: str = Field(description="Normalized distribution owning the extension.")
    version: str = Field(description="Release that last connected successfully.")
    wheel_sha256: str = Field(description="SHA-256 of the activated wheel bytes.")
    generation: str = Field(description="Deployment selected at successful activation.")
    created_at: datetime = Field(description="Time of first activation.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")


# AOA requires the CoreEntity suffix on the registered class.
EnabledExtension = EnabledExtensionCoreEntity
