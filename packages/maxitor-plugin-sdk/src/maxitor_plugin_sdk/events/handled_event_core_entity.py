"""An event already applied in this organization."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.events.receipts_domain import ReceiptsDomain


@entity(description="Event identity committed with the local business effect", domain=ReceiptsDomain)
class HandledEventCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Original event identity")
    organization_id: UUID = Field(description="Organization owning the subscriber queue")
    queue_position: int = Field(description="Position in the subscriber's organization queue.")
    created_at: datetime = Field(description="Time of the first successful processing")
    updated_at: datetime | None = Field(description="Last change time")
