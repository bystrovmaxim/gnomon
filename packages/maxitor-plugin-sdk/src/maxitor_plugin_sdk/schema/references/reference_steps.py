"""One durable recovery obligation for one operation and generation."""

from sqlalchemy import (
    UUID,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
    text,
)

reference_steps = Table(
    "reference_steps",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("reference_operation_id", UUID, nullable=False, comment="Operation fixed by the initiating consumer."),
    Column("reference_attachment_id", UUID, nullable=False, comment="Exact attachment generation supplied by the consumer."),
    Column("reference_step_code", Text, nullable=False, comment="Requested evidence from reference_step_codes."),
    Column("acknowledged_at", DateTime(timezone=True), nullable=True, comment="Time of verified acknowledgement. NULL while pending."),
    Column("claim_id", UUID, nullable=True, comment="Worker claim guarding acknowledgement. NULL while unclaimed."),
    Column("claim_expires_at", DateTime(timezone=True), nullable=True, comment="Time the active claim may be replaced. NULL while unclaimed."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_steps_pk"),
    ForeignKeyConstraint(["organization_id", "reference_operation_id"], ["reference_operations.organization_id", "reference_operations.id"], name="reference_step_operation", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["organization_id", "reference_attachment_id"], ["reference_attachments.organization_id", "reference_attachments.id"], name="reference_step_generation", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["reference_step_code"], ["reference_step_codes.code"], name="reference_step_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "reference_operation_id", "reference_attachment_id", "reference_step_code", name="reference_step_identity"),
    CheckConstraint("(claim_id IS NULL) = (claim_expires_at IS NULL)", name="reference_step_claim"),
    comment="One durable recovery obligation for one operation and generation.",
)

Index("reference_step_pending", reference_steps.c.organization_id, reference_steps.c.reference_operation_id, reference_steps.c.claim_expires_at, postgresql_where=text("acknowledged_at IS NULL"), info={"description": "Find pending work by operation and claim expiry."})
