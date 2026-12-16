"""One channel per parent and selected value."""

from schema.plugins.channel_codes import channel_codes
from schema.plugins.event_tables import record
from schema.plugins.plugin_event_subscriptions import plugin_event_subscriptions
from sqlalchemy import UUID, Column, ForeignKey, Text, UniqueConstraint

plugin_event_channels = record(
    "plugin_event_channels",
    "One explicit channel in the event contract.",
    Column(
        "plugin_event_subscription_id",
        UUID,
        ForeignKey(plugin_event_subscriptions.c.id),
        nullable=False,
        comment="Owner from plugin_event_subscriptions.",
    ),
    Column(
        "channel_code",
        Text,
        ForeignKey(channel_codes.c.code),
        nullable=False,
        comment="Selected channel from channel_codes.",
    ),
    UniqueConstraint("plugin_event_subscription_id", "channel_code"),
)
