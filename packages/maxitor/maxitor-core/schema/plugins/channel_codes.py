"""Storage projection of the event channel dictionary."""

from schema.plugins.event_tables import metadata, timestamps
from sqlalchemy import Boolean, Column, Table, Text

channel_codes = Table(
    "channel_codes",
    metadata,
    Column("code", Text, primary_key=True, nullable=False, comment="Stable event channel code."),
    Column("display_name", Text, nullable=False, comment="English label of the channel."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether new declarations must stop using this code."),
    *timestamps(),
    comment="Closed event channel dictionary.",
)
CODES = ("debug", "business", "security", "compliance", "error")
