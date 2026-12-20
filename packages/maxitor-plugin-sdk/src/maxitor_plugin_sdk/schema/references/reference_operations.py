"""Immutable request and retained local outcome of a slot change."""

from sqlalchemy import (
    UUID,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    text,
)

reference_operations = Table(
    "reference_operations",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("reference_slot_id", UUID, nullable=False, comment="Slot in the same organization whose version controls the edit."),
    Column("organization_code", Text, nullable=False, comment="Organization route for service renewal. Always recheck the organization UUID."),
    Column("subject_reference_attachment_id", UUID, nullable=False, comment="Candidate generation or the generation being detached."),
    Column("previous_reference_attachment_id", UUID, nullable=True, comment="Replaced generation in the same slot. NULL outside replacement."),
    Column("reference_action_code", Text, nullable=False, comment="Requested change from reference_action_codes."),
    Column("expected_slot_version", BigInteger, nullable=False, comment="Version the editor observed."),
    Column("request_fingerprint", Text, nullable=False, comment="Digest of the immutable business input without credentials or route information."),
    Column("reference_operation_state", Text, nullable=False, comment="Local result from reference_operation_states."),
    Column("retry_count", Integer, nullable=False, comment="Number of unsuccessful automatic recovery attempts."),
    Column("next_retry_at", DateTime(timezone=True), nullable=True, comment="Scheduled retry. NULL when automatic retry is not due."),
    Column("last_error_code", Text, nullable=True, comment="Safe error from reference_error_codes. NULL when there was no failure."),
    Column("actor_id", UUID, nullable=True, comment="Verified member who initiated the change. NULL for imported state."),
    Column("resulting_slot_version", BigInteger, nullable=True, comment="Committed slot version, NULL until the change is saved."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_operations_pk"),
    ForeignKeyConstraint(["organization_id", "reference_slot_id"], ["reference_slots.organization_id", "reference_slots.id"], name="reference_operation_slot", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["organization_id", "reference_slot_id", "subject_reference_attachment_id"], ["reference_attachments.organization_id", "reference_attachments.reference_slot_id", "reference_attachments.id"], name="reference_operation_subject", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["organization_id", "reference_slot_id", "previous_reference_attachment_id"], ["reference_attachments.organization_id", "reference_attachments.reference_slot_id", "reference_attachments.id"], name="reference_operation_previous", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["reference_action_code"], ["reference_action_codes.code"], name="reference_action_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["reference_operation_state"], ["reference_operation_states.state"], name="reference_operation_state", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["last_error_code"], ["reference_error_codes.code"], name="reference_operation_error", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    CheckConstraint("(reference_action_code = 'replace' AND previous_reference_attachment_id IS NOT NULL AND previous_reference_attachment_id <> subject_reference_attachment_id) OR (reference_action_code <> 'replace' AND previous_reference_attachment_id IS NULL)", name="reference_operation_previous_required"),
    CheckConstraint("expected_slot_version >= 0 AND retry_count >= 0", name="reference_operation_version"),
    CheckConstraint("(reference_operation_state = 'saved' AND resulting_slot_version IS NOT NULL AND resulting_slot_version = expected_slot_version + 1) OR (reference_operation_state <> 'saved' AND resulting_slot_version IS NULL)", name="reference_operation_result"),
    comment="Immutable request and retained local outcome of a slot change.",
)

Index("reference_operation_origin", reference_operations.c.organization_id, reference_operations.c.subject_reference_attachment_id, unique=True, postgresql_where=text("reference_action_code IN ('attach', 'replace')"), info={"description": "Find the sole originating change for each candidate."})
Index("reference_operation_replaced", reference_operations.c.organization_id, reference_operations.c.previous_reference_attachment_id, info={"description": "Find the release obligation after replacing a generation."})
Index("reference_operation_due", reference_operations.c.organization_id, reference_operations.c.next_retry_at, reference_operations.c.id, postgresql_where=text("next_retry_at IS NOT NULL"), info={"description": "Read due operations in order within an organization."})
