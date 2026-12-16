"""Permanent acceptance identity for a routed event."""

from sqlalchemy import UUID, Column, DateTime, MetaData, Table, Text

event_acceptances = Table(
    "event_acceptances",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("writer_key", Text, nullable=False, comment="Authenticated writer."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    comment="Permanent acceptance identity for a routed event.",
)
