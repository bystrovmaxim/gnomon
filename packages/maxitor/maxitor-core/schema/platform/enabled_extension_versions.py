# packages/maxitor/maxitor-core/schema/platform/enabled_extension_versions.py
"""Half-open periods of successful activation for one stable identity."""

from sqlalchemy import UUID, Column, Computed, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text
from sqlalchemy.dialects.postgresql import TSTZRANGE, ExcludeConstraint

enabled_extension_versions = Table(
    "enabled_extension_versions",
    MetaData(schema="platform"),
    Column("id", UUID, nullable=False, comment="Stable row identity from enabled_extensions."),
    Column("valid_from_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of this release period."),
    Column("valid_to_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL for the current period."),
    Column("valid_during", TSTZRANGE, Computed("tstzrange(valid_from_at, valid_to_at)", persisted=True), nullable=False, comment="Period of validity for overlap checks."),
    Column("author_id", UUID, nullable=True, comment="Opening actor. NULL for a system activation."),
    Column("operation", Text, nullable=False, comment="Operation that opened the period."),
    Column("closed_by", UUID, nullable=True, comment="Closing actor. NULL while open or for a system change."),
    Column("closed_operation", Text, nullable=True, comment="Operation that ended the period. NULL while open."),
    Column("extension_key", Text, nullable=False, comment="Stable ASCII identifier from the extension passport."),
    Column("package_name", Text, nullable=False, comment="Normalized distribution owning the extension."),
    Column("version", Text, nullable=False, comment="Release that last connected successfully."),
    Column("wheel_sha256", Text, nullable=False, comment="SHA-256 of the activated wheel bytes."),
    Column("generation", Text, nullable=False, comment="Deployment selected at successful activation."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of first activation."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until the first update."),
    PrimaryKeyConstraint("id", "valid_from_at"),
    ExcludeConstraint(("id", "="), ("valid_during", "&&"), name="enabled_extension_versions_no_overlap", using="gist"),
    comment="History of each successfully activated extension.",
)
Index("enabled_extension_versions_open", enabled_extension_versions.c.id, unique=True, postgresql_where=enabled_extension_versions.c.valid_to_at.is_(None), info={"description": "At most one open period per enabled extension."})
