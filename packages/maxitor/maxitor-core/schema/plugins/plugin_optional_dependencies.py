# packages/maxitor/maxitor-core/schema/plugins/plugin_optional_dependencies.py
"""Only the declaring release belongs to the local registry."""

from sqlalchemy import UUID, Column, DateTime, ForeignKey, Index, MetaData, Table, Text, UniqueConstraint

metadata = MetaData(schema="plugins")
# The existing marketplace migration owns this table. Only its key is needed for offline FK resolution.
version = Table("plugin_version", metadata, Column("id", UUID, primary_key=True))
plugin_optional_dependencies = Table(
    "plugin_optional_dependencies",
    metadata,
    Column("id", UUID, nullable=False, primary_key=True, comment="Stable declaration identity."),
    Column("plugin_version_id", UUID, ForeignKey(version.c.id, name="plugin_optional_dependency_owner"), nullable=False, comment="Consumer release that owns the declaration."),
    Column("passport_id", Text, nullable=False, comment="Expected provider passport identity."),
    Column("provider_name", Text, nullable=False, comment="Expected short name for navigation and API calls."),
    Column("version_range", Text, nullable=False, comment="Accepted versions exactly as declared."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    UniqueConstraint("plugin_version_id", "passport_id", name="plugin_optional_dependency_identity"),
    UniqueConstraint("plugin_version_id", "provider_name", name="plugin_optional_dependency_name"),
    comment="An optional plugin declared by one reviewed release.",
)
Index("plugin_optional_dependencies_by_provider", plugin_optional_dependencies.c.passport_id, info={"description": "Find releases declaring this optional provider."})

GRANTS = "GRANT SELECT, INSERT ON plugin_optional_dependencies, plugin_optional_dependency_versions TO maxitor_installer;"
