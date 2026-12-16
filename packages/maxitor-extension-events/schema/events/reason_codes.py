"""Private dictionary for the reason of an event."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, Table, Text

reason_codes = Table(
    "reason_codes",
    MetaData(schema="ext_events"),
    Column("code", Text, primary_key=True, nullable=False, comment="Stable event reason code."),
    Column("display_name", Text, nullable=False, comment="English label for this code."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether new records must stop using this code."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the row was recorded."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    comment="Closed event reason dictionary.",
)
CODES = (
    "invalid_record",
    "invalid_timestamp",
    "unknown_organization",
    "writer_disabled",
    "undeclared_event",
    "invalid_payload",
    "identity_conflict",
)
