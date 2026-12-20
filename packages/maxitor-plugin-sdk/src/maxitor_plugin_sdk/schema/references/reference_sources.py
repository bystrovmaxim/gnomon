"""One lifetime of an object using an external target."""

from sqlalchemy import UUID, CheckConstraint, Column, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text, text

reference_sources = Table(
    "reference_sources",
    MetaData(),
    Column("id", UUID, nullable=False, comment="Stable identity supplied by the writer."),
    Column("organization_id", UUID, nullable=False, comment="Organization to which this record belongs."),
    Column("consumer_organization_plugin_id", UUID, nullable=False, comment="Continuous installation of the source plugin in this organization."),
    Column("source_type", Text, nullable=False, comment="Type published by the referring plugin."),
    Column("source_key", Text, nullable=False, comment="Public source key for this lifetime."),
    Column("closed_at", DateTime(timezone=True), nullable=True, comment="Time this lifetime ended. NULL while the object remains live."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("organization_id", "id", name="reference_sources_pk"),
    CheckConstraint("octet_length(source_key) BETWEEN 1 AND 128 AND octet_length(source_key) = char_length(source_key)", name="source_key_ascii"),
    comment="One lifetime of an object using an external target.",
)

Index("reference_sources_live", reference_sources.c.organization_id, reference_sources.c.consumer_organization_plugin_id, reference_sources.c.source_type, reference_sources.c.source_key, unique=True, postgresql_where=text("closed_at IS NULL"), info={"description": "Look up the only live source with this public identity."})
