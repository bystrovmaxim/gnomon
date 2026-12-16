"""Storage projection of the event level dictionary."""

from schema.plugins.event_tables import metadata, timestamps
from sqlalchemy import Boolean, Column, Table, Text

level_codes = Table(
    "level_codes",
    metadata,
    Column("code", Text, primary_key=True, nullable=False, comment="Stable event level code."),
    Column("display_name", Text, nullable=False, comment="English label of the level."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether new declarations must stop using this code."),
    *timestamps(),
    comment="Closed event level dictionary.",
)
CODES = ("info", "warning", "critical")
