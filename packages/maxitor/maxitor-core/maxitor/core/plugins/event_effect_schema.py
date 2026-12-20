"""Effects of one prospective change on one subscriber and source."""

from __future__ import annotations

from maxitor.core.plugins.subscription_schema import SubscriptionSchema
from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class EventEffectSchema(BaseSchema):
    writer: str = Field(description="Canonical source passport")
    subscriber: str = Field(description="Canonical subscriber passport")
    before_kind: str = Field(description="Current basis of access")
    after_kind: str = Field(description="Proposed basis of access")
    before: tuple[SubscriptionSchema, ...] = Field(description="Current rules for this pair")
    after: tuple[SubscriptionSchema, ...] = Field(description="Proposed rules for this pair")
    affected: int = Field(default=0, description="Distinct unresolved positions losing permission or a receiver")
    in_flight: int = Field(default=0, description="Outstanding subset of affected positions")
    reason: str = Field(default="", description="Safe explanation of the change")

    @staticmethod
    def incoming(effects: tuple[EventEffectSchema, ...], subscriber: str) -> list[SubscriptionSchema]:
        """Current filters for a subscriber without the outgoing side of the same review."""
        return [rule for effect in effects if effect.subscriber == subscriber for rule in effect.before]
