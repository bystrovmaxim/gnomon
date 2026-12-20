"""Owner result retained even when cancellation reaches the owner before reservation."""

from sqlalchemy import (
    UUID,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

reference_decisions = Table(
    "reference_decisions",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("owner_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the target owner in this organization."),
    Column("consumer_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the source plugin in this organization."),
    Column("reference_operation_id", UUID, nullable=False, comment="Operation fixed by the initiating consumer."),
    Column("reference_attachment_id", UUID, nullable=False, comment="Exact attachment generation supplied by the consumer."),
    Column("reference_step_code", Text, nullable=False, comment="Requested step from reference_step_codes."),
    Column("reference_outcome_code", Text, nullable=False, comment="Recorded result from reference_outcome_codes."),
    Column("request_fingerprint", Text, nullable=False, comment="Digest of the immutable request without temporary credentials."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_decisions_pk"),
    ForeignKeyConstraint(["reference_step_code"], ["reference_step_codes.code"], name="reference_step_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["reference_outcome_code"], ["reference_outcome_codes.code"], name="reference_outcome_code", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "owner_organization_plugin_id", "consumer_organization_plugin_id", "reference_operation_id", "reference_attachment_id", "reference_step_code", name="reference_decision_request"),
    comment="Owner result retained even when cancellation reaches the owner before reservation.",
)

Index("reference_decision_generation", reference_decisions.c.organization_id, reference_decisions.c.owner_organization_plugin_id, reference_decisions.c.consumer_organization_plugin_id, reference_decisions.c.reference_attachment_id, reference_decisions.c.reference_step_code, info={"description": "Find a cancellation even before a protection exists."})
