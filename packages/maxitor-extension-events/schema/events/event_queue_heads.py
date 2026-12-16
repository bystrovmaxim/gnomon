"""First unresolved delivery in a queue."""

from events.event_queues import event_queues
from sqlalchemy import (
    UUID,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    MetaData,
    Table,
    UniqueConstraint,
)

event_queue_heads = Table(
    "event_queue_heads",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("event_queue_id", UUID, ForeignKey(event_queues.c.id), nullable=False, comment="Queue with this head."),
    Column(
        "acknowledged_mark", BigInteger, nullable=False, comment="First unresolved position or next unused position."
    ),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("event_queue_id"),
    CheckConstraint("acknowledged_mark >= 1"),
    comment="First unresolved delivery in a queue.",
)
