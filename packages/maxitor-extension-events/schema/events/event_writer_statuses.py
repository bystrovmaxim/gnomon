"""Latest process health report without payloads."""

from sqlalchemy import UUID, BigInteger, Column, DateTime, MetaData, Table, Text, UniqueConstraint

event_writer_statuses = Table(
    "event_writer_statuses",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("writer_key", Text, nullable=False, comment="Verified writer."),
    Column("process_id", Text, nullable=False, comment="Reporting process."),
    Column("pending_bytes", BigInteger, nullable=False, comment="Pending canonical bytes."),
    Column(
        "oldest_pending_at", DateTime(timezone=True), nullable=True, comment="Oldest pending time. NULL when empty."
    ),
    Column("write_error_at", DateTime(timezone=True), nullable=True, comment="Last error time. NULL before failure."),
    Column(
        "limit_refused_at", DateTime(timezone=True), nullable=True, comment="Last limit refusal. NULL until observed."
    ),
    Column("reported_at", DateTime(timezone=True), nullable=False, comment="Time of the sample."),
    Column("failures", BigInteger, nullable=False, comment="Total failed writes."),
    Column("limit_refusals", BigInteger, nullable=False, comment="Total limit refusals."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("writer_key", "process_id"),
    comment="Latest process health report without payloads.",
)
