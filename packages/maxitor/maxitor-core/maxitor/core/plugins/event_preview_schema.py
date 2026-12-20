"""Public installation scope, without event payloads or credentials."""

from maxitor.core.plugins.actions.inspect_plugin_change_action import ChangeEffectSchema
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.event_source_schema import EventSourceSchema
from maxitor.core.plugins.subscription_schema import SubscriptionSchema
from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class EventPreviewSchema(BaseSchema):
    withdrawal: tuple[ChangeEffectSchema, ...] = Field(default=(), description="Effects when the current authorization ends")
    effects: tuple[ChangeEffectSchema, ...] = Field(default=(), description="Optional effects of granting access")
    event_effects: tuple[EventEffectSchema, ...] = Field(default=(), description="Optional rules on both endpoints")
    subscriptions: list[SubscriptionSchema] = Field(description="Incoming filters")
    journal: bool = Field(description="Separate organization-wide approval requested")
    sources: list[EventSourceSchema] = Field(description="Enabled journal sources and gaps")
    installation: str = Field(description="Current or proposed installation id")
    version_id: str = Field(description="Reviewed release id")
    generation: str | None = Field(description="Active grant identity")
    review: str = Field(description="Confirmation bound to this tab and exact plan")
