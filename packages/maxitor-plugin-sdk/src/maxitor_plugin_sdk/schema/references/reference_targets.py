"""An object during one uninterrupted period of publication."""

from sqlalchemy import UUID, CheckConstraint, Column, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text, text

reference_targets = Table(
    "reference_targets",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("owner_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the target owner in this organization."),
    Column("target_type", Text, nullable=False, comment="Public type declared by the owner."),
    Column("target_key", Text, nullable=False, comment="Case-sensitive public object key."),
    Column("closed_at", DateTime(timezone=True), nullable=True, comment="Time this lifetime ended. NULL while the object remains live."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_targets_pk"),
    CheckConstraint("octet_length(target_key) BETWEEN 1 AND 128 AND octet_length(target_key) = char_length(target_key)", name="target_key_ascii"),
    comment="An object during one uninterrupted period of publication.",
)

Index("reference_targets_live", reference_targets.c.organization_id, reference_targets.c.owner_organization_plugin_id, reference_targets.c.target_type, reference_targets.c.target_key, unique=True, postgresql_where=text("closed_at IS NULL"), info={"description": "One open lifetime for each public object."})
