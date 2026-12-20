"""The only fields returned to a member after the source and target checks."""

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class VisibleReference(BaseSchema):
    plugin: str = Field(description="Registered plugin title")
    title: str = Field(description="Source label returned for this reader")
