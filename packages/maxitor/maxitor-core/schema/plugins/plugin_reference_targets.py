"""Public target types belong to the exact release that declared them."""

from sqlalchemy import UUID, Column, DateTime, ForeignKeyConstraint, Integer, MetaData, Table, Text, UniqueConstraint

metadata = MetaData(schema="plugins")
version = Table("plugin_version", metadata, Column("id", UUID, primary_key=True))
plugin_reference_targets = Table(
    "plugin_reference_targets",
    metadata,
    Column("id", UUID, nullable=False, primary_key=True, comment="Stable declaration identity."),
    Column("plugin_version_id", UUID, nullable=False, comment="Owner release declaring the public type."),
    Column("target_type", Text, nullable=False, comment="Public type of the protected object."),
    Column("contract_version", Integer, nullable=False, comment="Version of the reference declaration contract."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    UniqueConstraint("plugin_version_id", "target_type", name="plugin_reference_target_identity"),
    ForeignKeyConstraint(["plugin_version_id"], [version.c.id], name="plugin_reference_target_release", ondelete="NO ACTION", onupdate="NO ACTION", use_alter=True),
    comment="A public reference target declared by one reviewed release.",
)

GRANTS = """REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON plugin_reference_targets, plugin_reference_target_versions FROM CURRENT_USER;
GRANT SELECT, INSERT ON plugin_reference_targets, plugin_reference_target_versions TO maxitor_installer;"""
