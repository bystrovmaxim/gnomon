"""The first position still requiring a receipt."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.events.receipts_domain import ReceiptsDomain


@entity(description="Highest verified mark of an organization queue", domain=ReceiptsDomain)
class EventReceiptMarkCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Organization identity used as the stable row id")
    organization_id: UUID = Field(description="Organization owning the subscriber queue")
    saved_mark: int = Field(description="First position still requiring a receipt.")
    created_at: datetime = Field(description="First delivery time")
    updated_at: datetime | None = Field(description="Last mark advancement time")
