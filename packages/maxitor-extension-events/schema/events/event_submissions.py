"""Current queue snapshot for the private events schema."""

from sqlalchemy import UUID, BigInteger, CheckConstraint, Column, DateTime, Identity, MetaData, Table, Text

event_submissions = Table(
    "event_submissions",
    MetaData(schema="ext_events"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Event identity assigned by the originating action logger."),
    Column("position", BigInteger, Identity(always=True), unique=True, nullable=False, comment="Intake order with gaps allowed after retries."),
    Column("writer_key", Text, nullable=False, comment="Verified plugin passport id or core."),
    Column("writer_release", Text, nullable=False, comment="Verified release of the writer."),
    Column("record", Text, nullable=True, comment="Sanitized pending record. NULL on refusal or after routing."),
    Column("reason", Text, nullable=True, comment="Permanent refusal code. NULL on acceptance."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the intake decision was made."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until an update."),
    CheckConstraint("reason IS NULL OR record IS NULL", name="refusal_without_record"),
    comment="One durable intake decision per event.",
)
