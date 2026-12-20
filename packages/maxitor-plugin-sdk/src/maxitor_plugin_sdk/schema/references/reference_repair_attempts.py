"""Each evaluated request to settle a verified abandoned reservation."""

from sqlalchemy import (
    UUID,
    Column,
    DateTime,
    ForeignKeyConstraint,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

reference_repair_attempts = Table(
    "reference_repair_attempts",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("owner_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the target owner in this organization."),
    Column("consumer_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the source plugin in this organization."),
    Column("actor_id", UUID, nullable=False, comment="Authorized administrator who requested the intervention."),
    Column("attempt_id", UUID, nullable=False, comment="Identity of one reviewed intervention."),
    Column("reference_operation_id", UUID, nullable=False, comment="Operation fixed by the initiating consumer."),
    Column("reference_attachment_id", UUID, nullable=False, comment="Exact attachment generation supplied by the consumer."),
    Column("reference_reason_code", Text, nullable=False, comment="Selected reason from reference_reason_codes."),
    Column("reference_outcome_code", Text, nullable=False, comment="Whether the owner honoured the request, from reference_outcome_codes."),
    Column("reason", Text, nullable=False, comment="Bounded operator statement recorded with this attempt."),
    Column("observed_decision", Text, nullable=False, comment="Decision observed by the operator when requesting the intervention."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_repair_attempts_pk"),
    ForeignKeyConstraint(["reference_reason_code"], ["reference_reason_codes.code"], name="reference_reason_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["reference_outcome_code"], ["reference_outcome_codes.code"], name="reference_outcome_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "owner_organization_plugin_id", "consumer_organization_plugin_id", "attempt_id", name="reference_repair_identity"),
    comment="Each evaluated request to settle a verified abandoned reservation.",
)
