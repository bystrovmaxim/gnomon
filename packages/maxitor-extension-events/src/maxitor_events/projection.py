"""Contract shared by ordinary subscription matching and the independent journal grant."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from maxitor.core.extension_api.events import Installation
from maxitor_plugin_sdk.events.projection import Document
from pydantic import BaseModel, ConfigDict, Field

from aoa.action_machine.model import BaseResult

type EligibleRules = tuple[Installation, list[Document], dict[bool, UUID]]


class Destination(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    subscriber: str
    since: datetime
    receiver: str
    kind: Literal["named", "any", "journal"]
    content: str = Field(repr=False)
    generation: UUID | None = None
    optional_period_id: UUID | None = Field(default=None, description="The selected optional input's private period")


class RoutesResult(BaseResult):
    destinations: tuple[Destination, ...] = Field(
        description="One approved projection per distinct destination", repr=False
    )
    reason: str | None = Field(default=None, description="Permanent refusal if the writer was ineligible")
