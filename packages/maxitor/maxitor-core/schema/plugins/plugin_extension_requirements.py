# packages/maxitor/maxitor-core/schema/plugins/plugin_extension_requirements.py
"""A version owns its requirements. The target extension may be absent."""

from sqlalchemy import UUID, Column, DateTime, ForeignKey, Index, MetaData, Table, Text, UniqueConstraint

metadata = MetaData(schema="plugins")
# The existing marketplace migration owns this table. Only its key is needed for offline FK resolution.
version = Table("plugin_version", metadata, Column("id", UUID, primary_key=True))
plugin_extension_requirements = Table(
    "plugin_extension_requirements",
    metadata,
    Column("id", UUID, nullable=False, primary_key=True, comment="Stable requirement identity."),
    Column("plugin_version_id", UUID, ForeignKey(version.c.id, name="plugin_extension_requirement_owner"), nullable=False, comment="Plugin version that declares this requirement."),
    Column("extension_key", Text, nullable=False, comment="Extension identifier from the plugin passport."),
    Column("version_range", Text, nullable=False, comment="Accepted versions exactly as declared."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    UniqueConstraint("plugin_version_id", "extension_key", name="plugin_extension_requirement_unique"),
    comment="One required extension and range from a plugin version.",
)
Index("plugin_extension_requirements_by_key", plugin_extension_requirements.c.extension_key, info={"description": "Find all versions requiring an extension."})

GRANTS = "GRANT SELECT, INSERT ON plugin_extension_requirements, plugin_extension_requirement_versions TO maxitor_installer;"
