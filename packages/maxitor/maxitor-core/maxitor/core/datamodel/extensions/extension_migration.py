# packages/maxitor/maxitor-core/maxitor/core/datamodel/extensions/extension_migration.py
"""One immutable commit in an extension's installer-owned migration ledger."""

from datetime import datetime
from uuid import UUID

from maxitor.core.extensions.extension_access_domain import ExtensionAccessDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Committed migrations for this private extension schema.", domain=ExtensionAccessDomain)
class ExtensionMigrationCoreEntity(BaseCoreEntity):
    """The release records the floor reached by this file even if a later binding fails."""

    id: UUID = Field(description="Record identity assigned by the migration runner.")
    ordinal: int = Field(description="Position in the ordered migration sequence.")
    name: str = Field(description="Unique migration filename relative to the package migration directory.")
    sha256: str = Field(description="SHA-256 of the original migration bytes.")
    release_version: str = Field(description="Release that committed this migration and raised the schema floor.")
    created_at: datetime = Field(description="Time of the migration transaction.")
    updated_at: datetime | None = Field(description="NULL throughout the life of this append-only record.")
