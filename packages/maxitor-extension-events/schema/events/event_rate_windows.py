"""Shared fixed-duration allowance across processes of one writer."""

from sqlalchemy import UUID, BigInteger, CheckConstraint, Column, DateTime, MetaData, Table, Text, UniqueConstraint

event_rate_windows = Table(
    "event_rate_windows",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("writer_key", Text, nullable=False, comment="Authenticated writer."),
    Column("window_start", DateTime(timezone=True), nullable=False, comment="Inclusive start of this allowance."),
    Column("accepted_count", BigInteger, nullable=False, comment="Number of reserved new events."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("writer_key"),
    CheckConstraint("accepted_count >= 0"),
    comment="Shared fixed-duration allowance across processes of one writer.",
)
