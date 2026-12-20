"""The filters and real triples an administrator can review."""

from datetime import datetime
from typing import Any

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class SubscriptionSchema(BaseSchema):
    writer: str = Field(description="Verified source")
    events: list[str] = Field(description="Names or any")
    channels: list[str] = Field(description="Channels or any")
    levels: list[str] = Field(description="Levels or any")
    future: bool = Field(description="This rule may receive future matches")
    sensitive: bool = Field(description="The scope includes sensitive channels or critical levels")
    matches: list[str] = Field(description="Current event/channel/level combinations")
    receiver: str = Field(description="Reviewed local action path")
    ordinal: int = Field(default=0, description="Position of this declaration in the release")
    optional: bool = Field(default=False, description="The source is a direct optional dependency")
    status: str = Field(default="active", description="Effective status of this rule")
    reason: str = Field(default="", description="Safe reason for an inactive or incompatible rule")
    starts: dict[str, datetime] = Field(default_factory=dict, description="Inclusive starts by event/channel/level")

    @staticmethod
    def filters(rule: dict[str, Any]) -> dict[str, Any]:
        """The established selector representation shared by required and optional reviews."""
        selectors = {key: ["any"] if rule[key] == "any" else sorted(rule[key]) for key in ("events", "channels", "levels")}
        return {
            **selectors,
            "sensitive": bool(
                set(selectors["channels"]) & {"any", "debug", "security", "compliance"}
                or set(selectors["levels"]) & {"any", "critical"}
            ),
            "future": any("any" in values for values in selectors.values()),
        }
