# packages/maxitor/maxitor-core/schema/plugins/plugin_extension_requirement_versions.py
"""Half-open periods of one plugin requirement."""

from sqlalchemy import UUID, Column, Computed, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text
from sqlalchemy.dialects.postgresql import TSTZRANGE, ExcludeConstraint

plugin_extension_requirement_versions = Table(
    "plugin_extension_requirement_versions",
    MetaData(schema="plugins"),
    Column("id", UUID, nullable=False, comment="Stable row identity from plugin_extension_requirements."),
    Column("valid_from_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of this release period."),
    Column("valid_to_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL for the current period."),
    Column("valid_during", TSTZRANGE, Computed("tstzrange(valid_from_at, valid_to_at)", persisted=True), nullable=False, comment="Period of validity for overlap checks."),
    Column("author_id", UUID, nullable=True, comment="Opening actor. NULL for a system change."),
    Column("operation", Text, nullable=False, comment="Operation that opened the period."),
    Column("closed_by", UUID, nullable=True, comment="Closing actor. NULL while open or for a system change."),
    Column("closed_operation", Text, nullable=True, comment="Operation that ended the period. NULL while open."),
    Column("plugin_version_id", UUID, nullable=False, comment="Plugin version that declares this requirement."),
    Column("extension_key", Text, nullable=False, comment="Extension identifier from the plugin passport."),
    Column("version_range", Text, nullable=False, comment="Accepted versions exactly as declared."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    PrimaryKeyConstraint("id", "valid_from_at"),
    ExcludeConstraint(("id", "="), ("valid_during", "&&"), name="plugin_extension_requirement_versions_no_overlap", using="gist"),
    comment="History of each declared extension requirement.",
)
Index("plugin_extension_requirement_versions_open", plugin_extension_requirement_versions.c.id, unique=True, postgresql_where=plugin_extension_requirement_versions.c.valid_to_at.is_(None), info={"description": "At most one open period per requirement."})
