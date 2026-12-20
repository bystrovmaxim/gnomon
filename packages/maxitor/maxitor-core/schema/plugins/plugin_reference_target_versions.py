"""Half-open history of public reference target declarations."""

from sqlalchemy import UUID, Column, Computed, DateTime, Index, Integer, MetaData, PrimaryKeyConstraint, Table, Text
from sqlalchemy.dialects.postgresql import TSTZRANGE, ExcludeConstraint

plugin_reference_target_versions = Table(
    "plugin_reference_target_versions",
    MetaData(schema="plugins"),
    Column("id", UUID, nullable=False, comment="Stable row identity from plugin_reference_targets."),
    Column("valid_from_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of this release period."),
    Column("valid_to_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL for the current period."),
    Column("valid_during", TSTZRANGE, Computed("tstzrange(valid_from_at, valid_to_at)", persisted=True), nullable=False, comment="Period of validity for overlap checks."),
    Column("author_id", UUID, nullable=True, comment="Opening actor. NULL for a system change."),
    Column("operation", Text, nullable=False, comment="Operation that opened the period."),
    Column("closed_by", UUID, nullable=True, comment="Closing actor. NULL while open or for a system change."),
    Column("closed_operation", Text, nullable=True, comment="Operation that ended the period. NULL while open."),
    Column("plugin_version_id", UUID, nullable=False, comment="Owner release declaring the public type."),
    Column("target_type", Text, nullable=False, comment="Public type of the protected object."),
    Column("contract_version", Integer, nullable=False, comment="Version of the reference declaration contract."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of marketplace acceptance."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of last change. NULL until the first update."),
    PrimaryKeyConstraint("id", "valid_from_at"),
    ExcludeConstraint(("id", "="), ("valid_during", "&&"), name="plugin_reference_target_versions_no_overlap", using="gist"),
    comment="History of each declared reference target type.",
)
Index("plugin_reference_target_versions_open", plugin_reference_target_versions.c.id, unique=True, postgresql_where=plugin_reference_target_versions.c.valid_to_at.is_(None), info={"description": "At most one open period per target declaration."})
