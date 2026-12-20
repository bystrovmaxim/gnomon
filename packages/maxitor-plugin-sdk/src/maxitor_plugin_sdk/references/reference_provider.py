"""An authorized installation pair resolved for this one request."""

from typing import Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import Identifier


class ReferenceProvider(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID = Field(description="Verified organization")
    consumer_organization_plugin_id: UUID = Field(description="Installation serving this request")
    owner_organization_plugin_id: UUID | None = Field(default=None, description="Selected provider on a live connection")
    owner: Identifier | None = Field(default=None, description="Verified provider path segment")

    @model_validator(mode="after")
    def paired(self) -> Self:
        if (self.owner is None) != (self.owner_organization_plugin_id is None):
            raise ValueError("incomplete provider identity")
        if self.owner_organization_plugin_id == self.consumer_organization_plugin_id:
            raise ValueError("self references are forbidden")
        return self
