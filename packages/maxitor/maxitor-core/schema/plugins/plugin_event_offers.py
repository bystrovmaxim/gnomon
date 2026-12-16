"""One offer per parent and selected value."""

from schema.plugins.channel_codes import channel_codes
from schema.plugins.event_tables import record
from schema.plugins.level_codes import level_codes
from schema.plugins.plugin_event_types import plugin_event_types
from sqlalchemy import UUID, Column, ForeignKey, Text, UniqueConstraint

plugin_event_offers = record(
    "plugin_event_offers",
    "One explicit offer in the event contract.",
    Column(
        "plugin_event_type_id",
        UUID,
        ForeignKey(plugin_event_types.c.id),
        nullable=False,
        comment="Owner from plugin_event_types.",
    ),
    Column(
        "channel_code",
        Text,
        ForeignKey(channel_codes.c.code),
        nullable=False,
        comment="Selected channel from channel_codes.",
    ),
    Column(
        "level_code", Text, ForeignKey(level_codes.c.code), nullable=False, comment="Selected level from level_codes."
    ),
    UniqueConstraint("plugin_event_type_id", "channel_code", "level_code"),
)
