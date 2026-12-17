"""One name per parent and selected value."""

from schema.plugins.event_tables import record
from schema.plugins.plugin_event_subscriptions import plugin_event_subscriptions
from sqlalchemy import UUID, Column, ForeignKey, Text, UniqueConstraint

plugin_event_names = record(
    "plugin_event_names",
    "One explicit name in the event contract.",
    Column(
        "plugin_event_subscription_id",
        UUID,
        ForeignKey(plugin_event_subscriptions.c.id),
        nullable=False,
        comment="Owner from plugin_event_subscriptions.",
    ),
    Column("name", Text, nullable=False, comment="Selected event name."),
    UniqueConstraint("plugin_event_subscription_id", "name"),
)
