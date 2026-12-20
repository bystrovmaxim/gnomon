"""One generation bound permanently to its slot and observed target."""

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

reference_attachments = Table(
    "reference_attachments",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("reference_slot_id", UUID, nullable=False, comment="Slot in the same organization whose version controls the edit."),
    Column("owner_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the target owner in this organization."),
    Column("owner_passport_id", Text, nullable=False, comment="Declared provider identity for discovery on restart. The installation must still match."),
    Column("target_type", Text, nullable=False, comment="Public type of the selected object."),
    Column("target_key", Text, nullable=False, comment="Exact public key observed when selecting the target."),
    Column("reference_target_id", UUID, nullable=False, comment="Lifetime of the target in its own installation."),
    Column("reference_attachment_state", Text, nullable=False, comment="Current status from reference_attachment_states."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_attachments_pk"),
    ForeignKeyConstraint(["organization_id", "reference_slot_id"], ["reference_slots.organization_id", "reference_slots.id"], name="reference_attachment_slot", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "reference_slot_id", "id", name="reference_attachment_generation"),
    ForeignKeyConstraint(["reference_attachment_state"], ["reference_attachment_states.state"], name="reference_attachment_state", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    CheckConstraint("octet_length(target_key) BETWEEN 1 AND 128 AND octet_length(target_key) = char_length(target_key)", name="target_key_ascii"),
    comment="One generation bound permanently to its slot and observed target.",
)

Index("reference_attachment_current", reference_attachments.c.organization_id, reference_attachments.c.reference_slot_id, unique=True, postgresql_where=text("reference_attachment_state = 'current'"), info={"description": "Only one generation can be the saved choice in each slot."})
Index("reference_attachment_owner", reference_attachments.c.organization_id, reference_attachments.c.owner_organization_plugin_id, reference_attachments.c.reference_attachment_state, info={"description": "Review active uses and unresolved generations by owner."})
