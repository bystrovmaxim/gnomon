"""One decoded opaque query value, optionally pinned to a saved lifetime."""

from uuid import UUID

from pydantic import ConfigDict

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import Identifier, ObjectKey


class ReferenceTargetRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Identifier
    key: ObjectKey
    source: Identifier
    relation: Identifier
    lifetime: UUID | None = None
