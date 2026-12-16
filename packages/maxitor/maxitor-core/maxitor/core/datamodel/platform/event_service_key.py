"""Current verifier for one core event process."""

from datetime import datetime
from uuid import UUID

from maxitor.core.domains import PlatformDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Current verifier for one core event process.", domain=PlatformDomain)
class EventServiceKeyCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    process_name: str = Field(description="Core writer process.")
    key_hash: str = Field(description="SHA-256 digest of the process key.", repr=False)
    revoked_at: datetime | None = Field(description="Revocation time. NULL while active.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
