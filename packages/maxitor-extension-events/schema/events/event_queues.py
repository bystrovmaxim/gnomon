"""One subscriber stream per organization."""

from sqlalchemy import UUID, BigInteger, CheckConstraint, Column, DateTime, MetaData, Table, Text, UniqueConstraint

event_queues = Table(
    "event_queues",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("subscriber_key", Text, nullable=False, comment="Subscriber passport identity."),
    Column("organization_id", UUID, nullable=False, comment="Organization that owns this stream."),
    Column("next_position", BigInteger, nullable=False, comment="Next unused position starting at one."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("subscriber_key", "organization_id"),
    CheckConstraint("next_position >= 1"),
    comment="One subscriber stream per organization.",
)
