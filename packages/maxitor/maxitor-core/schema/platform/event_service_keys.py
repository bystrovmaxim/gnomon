"""Current verifier for one core event process."""

from sqlalchemy import UUID, CheckConstraint, Column, DateTime, MetaData, Table, Text, UniqueConstraint

event_service_keys = Table(
    "event_service_keys",
    MetaData(schema="platform"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
    Column("process_name", Text, nullable=False, comment="Core writer process."),
    Column("key_hash", Text, nullable=False, comment="SHA-256 digest of the process key."),
    Column("revoked_at", DateTime(timezone=True), nullable=True, comment="Revocation time. NULL while active."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
    Column(
        "updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."
    ),
    UniqueConstraint("process_name"),
    UniqueConstraint("key_hash"),
    CheckConstraint("process_name IN ('installer', 'runner', 'worker')"),
    CheckConstraint("key_hash ~ '^[0-9a-f]{64}$'"),
    comment="Current verifier for one core event process.",
)
