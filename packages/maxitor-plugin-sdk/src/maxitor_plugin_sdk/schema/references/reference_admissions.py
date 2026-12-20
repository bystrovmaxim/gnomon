"""Local write admission across both roles of one installed plugin."""

from sqlalchemy import (
    UUID,
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

reference_admissions = Table(
    "reference_admissions",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("organization_plugin_id", UUID, nullable=False, comment="Plugin installation in the current organization."),
    Column("reference_admission_state", Text, nullable=False, comment="Current state from reference_admission_states."),
    Column("maintenance_operation_id", UUID, nullable=True, comment="Maintenance request holding this installation. NULL outside a maintenance request."),
    Column("admission_epoch", BigInteger, nullable=False, comment="Monotonic epoch of the latest admission change."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_admissions_pk"),
    ForeignKeyConstraint(["reference_admission_state"], ["reference_admission_states.state"], name="reference_admission_state", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "organization_plugin_id", name="reference_admission_installation"),
    CheckConstraint("maintenance_operation_id IS NULL OR reference_admission_state = 'held'", name="reference_admission_hold"),
    CheckConstraint("admission_epoch >= 0", name="reference_admission_epoch"),
    comment="Local write admission across both roles of one installed plugin.",
)
