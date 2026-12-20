"""Stable place for one link on a source, even while empty."""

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

reference_slots = Table(
    "reference_slots",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("reference_source_id", UUID, nullable=False, comment="Local source lifetime that owns the slot."),
    Column("relation", Text, nullable=False, comment="Declared purpose of the link."),
    Column("slot_key", Text, nullable=False, comment="Public slot key independent of display order."),
    Column("slot_version", BigInteger, nullable=False, comment="Version retained across edits and removal."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_slots_pk"),
    ForeignKeyConstraint(["organization_id", "reference_source_id"], ["reference_sources.organization_id", "reference_sources.id"], name="reference_slot_source", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    UniqueConstraint("organization_id", "reference_source_id", "relation", "slot_key", name="reference_slot_identity"),
    CheckConstraint("octet_length(slot_key) BETWEEN 1 AND 128 AND octet_length(slot_key) = char_length(slot_key)", name="slot_key_ascii"),
    CheckConstraint("slot_version >= 0", name="reference_slot_version"),
    comment="Stable place for one link on a source, even while empty.",
)
