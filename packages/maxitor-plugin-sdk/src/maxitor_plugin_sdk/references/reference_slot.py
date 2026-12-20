"""One stable location for the use and the version read before the operation."""

from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import ObjectKey


class ReferenceSlot(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    key: ObjectKey
    version: int = Field(ge=0, strict=True)
