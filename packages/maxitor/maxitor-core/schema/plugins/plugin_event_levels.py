"""One level per parent and selected value."""

from schema.plugins.event_tables import record
from schema.plugins.level_codes import level_codes
from schema.plugins.plugin_event_subscriptions import plugin_event_subscriptions
from sqlalchemy import UUID, Column, ForeignKey, Text, UniqueConstraint

plugin_event_levels = record(
    "plugin_event_levels",
    "One explicit level in the event contract.",
    Column(
        "plugin_event_subscription_id",
        UUID,
        ForeignKey(plugin_event_subscriptions.c.id),
        nullable=False,
        comment="Owner from plugin_event_subscriptions.",
    ),
    Column(
        "level_code", Text, ForeignKey(level_codes.c.code), nullable=False, comment="Selected level from level_codes."
    ),
    UniqueConstraint("plugin_event_subscription_id", "level_code"),
)
