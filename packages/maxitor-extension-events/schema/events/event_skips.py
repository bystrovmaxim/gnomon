"""Compliance record for one skipped queue position."""

from events.event_queues import event_queues
from sqlalchemy import UUID, BigInteger, Column, DateTime, ForeignKey, MetaData, Table, UniqueConstraint

event_skips = Table(
    "event_skips",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column(
        "event_queue_id", UUID, ForeignKey(event_queues.c.id), nullable=False, comment="Queue of the skipped event."
    ),
    Column("position", BigInteger, nullable=False, comment="Skipped position."),
    Column("event_id", UUID, nullable=False, comment="Skipped event identity."),
    Column("actor_id", UUID, nullable=False, comment="Administrator who skipped the event."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("event_queue_id", "position"),
    comment="Compliance record for one skipped queue position.",
)
