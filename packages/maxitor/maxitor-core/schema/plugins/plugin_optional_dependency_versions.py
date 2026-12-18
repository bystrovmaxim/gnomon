# packages/maxitor/maxitor-core/schema/plugins/plugin_optional_dependency_versions.py
"""Half-open periods of an optional plugin declaration."""

from sqlalchemy import UUID, Column, Computed, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text
from sqlalchemy.dialects.postgresql import TSTZRANGE, ExcludeConstraint

plugin_optional_dependency_versions = Table(
    "plugin_optional_dependency_versions",
    MetaData(schema="plugins"),
    Column("id", UUID, nullable=False, comment="Stable row identity from plugin_optional_dependencies."),
    Column("valid_from_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of this release period."),
    Column("valid_to_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL for the current period."),
    Column("valid_during", TSTZRANGE, Computed("tstzrange(valid_from_at, valid_to_at)", persisted=True), nullable=False, comment="Period of validity for overlap checks."),
    Column("author_id", UUID, nullable=True, comment="Opening actor. NULL for a system change."),
    Column("operation", Text, nullable=False, comment="Operation that opened the period."),
    Column("closed_by", UUID, nullable=True, comment="Closing actor. NULL while open or for a system change."),
    Column("closed_operation", Text, nullable=True, comment="Operation that ended the period. NULL while open."),
    Column("plugin_version_id", UUID, nullable=False, comment="Consumer release that owns the declaration."),
    Column("passport_id", Text, nullable=False, comment="Expected provider passport identity."),
    Column("provider_name", Text, nullable=False, comment="Expected short name for navigation and API calls."),
    Column("version_range", Text, nullable=False, comment="Accepted versions exactly as declared."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    PrimaryKeyConstraint("id", "valid_from_at"),
    ExcludeConstraint(("id", "="), ("valid_during", "&&"), name="plugin_optional_dependency_versions_no_overlap", using="gist"),
    comment="History of each declared optional dependency.",
)
Index("plugin_optional_dependency_versions_open", plugin_optional_dependency_versions.c.id, unique=True, postgresql_where=plugin_optional_dependency_versions.c.valid_to_at.is_(None), info={"description": "At most one open period per declaration."})
