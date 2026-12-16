"""Coverage of one enabled version."""

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class EventSourceSchema(BaseSchema):
    writer: str = Field(description="Source passport identity")
    version: str = Field(description="Selected release")
    capture: bool = Field(description="Typed organization capture is supported")
