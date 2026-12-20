"""Only the consuming release is local. An optional owner may never be installed."""

from sqlalchemy import (
    UUID,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData(schema="plugins")
version = Table("plugin_version", metadata, Column("id", UUID, primary_key=True))
plugin_reference_uses = Table(
    "plugin_reference_uses",
    metadata,
    Column("id", UUID, nullable=False, primary_key=True, comment="Stable declaration identity."),
    Column("plugin_version_id", UUID, nullable=False, comment="Consumer release declaring the use."),
    Column("owner_passport_id", Text, nullable=False, comment="Full passport identity of the expected owner."),
    Column("target_type", Text, nullable=False, comment="Public type of the protected object."),
    Column("source_type", Text, nullable=False, comment="Consumer type that holds the reference."),
    Column("relation", Text, nullable=False, comment="Named relationship from the source to the target."),
    Column("contract_version", Integer, nullable=False, comment="Version of the reference declaration contract."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    UniqueConstraint("plugin_version_id", "owner_passport_id", "target_type", "source_type", "relation", name="plugin_reference_use_identity"),
    ForeignKeyConstraint(["plugin_version_id"], [version.c.id], name="plugin_reference_use_release", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    comment="A protected reference use declared by one reviewed release.",
)
Index("plugin_reference_uses_by_owner", plugin_reference_uses.c.owner_passport_id, info={"description": "Find releases using this owner on a change of selection."})

GRANTS = """REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON plugin_reference_uses, plugin_reference_use_versions FROM CURRENT_USER;
GRANT SELECT, INSERT ON plugin_reference_uses, plugin_reference_use_versions TO maxitor_installer;"""
