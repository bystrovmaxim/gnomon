"""Private dictionary for the resolution of an event."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, Table, Text

resolution_codes = Table(
    "resolution_codes",
    MetaData(schema="ext_events"),
    Column("code", Text, primary_key=True, nullable=False, comment="Stable event resolution code."),
    Column("display_name", Text, nullable=False, comment="English label for this code."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether new records must stop using this code."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the row was recorded."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    comment="Closed event resolution dictionary.",
)
CODES = ("delivered", "skipped", "ineligible", "revoked")
