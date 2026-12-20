"""The opaque public key and the particular incarnation chosen by the member."""

from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")]
ObjectKey = Annotated[str, Field(pattern=r"^[\x01-\x7f]{1,128}$")]


class ReferenceObject(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Identifier
    key: ObjectKey
    lifetime: UUID
