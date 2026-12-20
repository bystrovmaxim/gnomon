"""An exact source attachment protecting a published target."""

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
)

protected_references = Table(
    "protected_references",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("reference_target_id", UUID, nullable=False, comment="Local lifetime in reference_targets."),
    Column("consumer_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the source plugin in this organization."),
    Column("reference_source_id", UUID, nullable=False, comment="Source lifetime at the consumer."),
    Column("reference_slot_id", UUID, nullable=False, comment="Stable attachment slot of that source."),
    Column("reference_attachment_id", UUID, nullable=False, comment="Exact attachment generation supplied by the consumer."),
    Column("reference_operation_id", UUID, nullable=False, comment="Operation fixed by the initiating consumer."),
    Column("protected_reference_state", Text, nullable=False, comment="Current value from protected_reference_states."),
    Column("source_type", Text, nullable=False, comment="Public consumer object type."),
    Column("source_key", Text, nullable=False, comment="Case-sensitive public source key."),
    Column("relation", Text, nullable=False, comment="Declared purpose of the link."),
    Column("slot_key", Text, nullable=False, comment="Stable slot key on the source."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="protected_references_pk"),
    ForeignKeyConstraint(["protected_reference_state"], ["protected_reference_states.state"], name="protected_reference_state", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    ForeignKeyConstraint(["organization_id", "reference_target_id"], ["reference_targets.organization_id", "reference_targets.id"], name="protected_reference_target", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "consumer_organization_plugin_id", "reference_attachment_id", name="protected_reference_generation"),
    CheckConstraint("octet_length(source_key) BETWEEN 1 AND 128 AND octet_length(source_key) = char_length(source_key)", name="source_key_ascii"),
    CheckConstraint("octet_length(slot_key) BETWEEN 1 AND 128 AND octet_length(slot_key) = char_length(slot_key)", name="slot_key_ascii"),
    comment="An exact source attachment protecting a published target.",
)

Index("protected_reference_target_state", protected_references.c.organization_id, protected_references.c.reference_target_id, protected_references.c.protected_reference_state, info={"description": "Find live blockers for one lifetime."})
Index("protected_reference_consumer_state", protected_references.c.organization_id, protected_references.c.consumer_organization_plugin_id, protected_references.c.protected_reference_state, info={"description": "Inspect protections belonging to one consumer."})
