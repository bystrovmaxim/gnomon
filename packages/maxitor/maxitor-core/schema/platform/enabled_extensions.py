# packages/maxitor/maxitor-core/schema/platform/enabled_extensions.py
"""Current deployment facts shared by all organizations."""

from sqlalchemy import UUID, Column, DateTime, MetaData, Table, Text, UniqueConstraint

enabled_extensions = Table(
    "enabled_extensions",
    MetaData(schema="platform"),
    Column("id", UUID, nullable=False, primary_key=True, comment="Stable row identity assigned at first activation."),
    Column("extension_key", Text, nullable=False, comment="Stable ASCII identifier from the extension passport."),
    Column("package_name", Text, nullable=False, comment="Normalized distribution owning the extension."),
    Column("version", Text, nullable=False, comment="Release that last connected successfully."),
    Column("wheel_sha256", Text, nullable=False, comment="SHA-256 of the activated wheel bytes."),
    Column("generation", Text, nullable=False, comment="Deployment selected at successful activation."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of first activation."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."),
    UniqueConstraint("extension_key", name="enabled_extensions_key_unique"),
    UniqueConstraint("package_name", name="enabled_extensions_package_unique"),
    comment="One installed release per extension identifier. All organizations share the same selection.",
)
