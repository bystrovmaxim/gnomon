"""Signed request context bound to a member or a specific backend in one organization."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from aoa.action_machine.model.base_schema import BaseSchema

ReferencePurpose = Literal["resolve", "open", "reserve", "status", "confirm", "cancel", "release", "candidates", "sources", "pending", "evidence", "reschedule", "redeliver", "repair"]
SETTLEMENT = frozenset({"status", "confirm", "cancel", "release", "repair"})
OPERATOR = frozenset({"pending", "evidence", "reschedule", "redeliver"})
INTERNAL = frozenset({"candidates", "sources"}) | OPERATOR


class VerifiedReferenceScope(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    purpose: ReferencePurpose
    organization_id: UUID
    user_id: UUID | None
    owner_organization_plugin_id: UUID
    owner_release_id: UUID
    owner_period: datetime
    consumer_organization_plugin_id: UUID | None
    consumer_release_id: UUID | None
    consumer_period: datetime | None
    request_digest: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def check_actor(self) -> Self:
        if (self.user_id is None) != (self.purpose in SETTLEMENT):
            raise ValueError("wrong principal for the reference operation")
        for value in (self.consumer_organization_plugin_id, self.consumer_release_id, self.consumer_period):
            if (value is None) != (self.purpose in {"candidates", "pending"}):
                raise ValueError("incomplete installation binding")
        if self.owner_organization_plugin_id == self.consumer_organization_plugin_id:
            raise ValueError("self references are forbidden")
        return self
