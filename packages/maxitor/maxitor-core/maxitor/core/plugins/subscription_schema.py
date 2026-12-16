"""The filters and real triples an administrator can review."""

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class SubscriptionSchema(BaseSchema):
    writer: str = Field(description="Verified source")
    events: list[str] = Field(description="Names or any")
    channels: list[str] = Field(description="Channels or any")
    levels: list[str] = Field(description="Levels or any")
    future: bool = Field(description="This rule may receive future matches")
    sensitive: bool = Field(description="The scope includes sensitive channels")
    matches: list[str] = Field(description="Current event/channel/level combinations")
    receiver: str = Field(description="Reviewed local action path")
