"""Final content-free refusal of one event."""

from events.reason_codes import reason_codes
from sqlalchemy import UUID, Column, DateTime, ForeignKey, MetaData, Table, Text, UniqueConstraint

event_refusals = Table(
    "event_refusals",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("writer_key", Text, nullable=False, comment="Authenticated writer."),
    Column("event_id", UUID, nullable=False, comment="Original event identity."),
    Column("reason_code", Text, ForeignKey(reason_codes.c.code), nullable=False, comment="Stable refusal reason."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("writer_key", "event_id"),
    comment="Final content-free refusal of one event.",
)
