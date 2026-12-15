# packages/maxitor/maxitor-core/schema/extensions/extension_migrations.py
"""Canonical definition instantiated once inside each new private schema."""

from sqlalchemy import UUID, Column, DateTime, Integer, MetaData, Table, Text, UniqueConstraint

extension_migrations = Table(
    "extension_migrations",
    MetaData(schema="extensions"),
    Column("id", UUID, nullable=False, primary_key=True, comment="Record identity assigned by the migration runner."),
    Column("ordinal", Integer, nullable=False, comment="Position in the ordered migration sequence."),
    Column("name", Text, nullable=False, comment="Unique migration filename relative to the package migration directory."),
    Column("sha256", Text, nullable=False, comment="SHA-256 of the original migration bytes."),
    Column("release_version", Text, nullable=False, comment="Release that committed this migration and raised the schema floor."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time of the migration transaction."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="NULL throughout the life of this append-only record."),
    UniqueConstraint("ordinal", name="extension_migrations_ordinal_unique"),
    UniqueConstraint("name", name="extension_migrations_name_unique"),
    comment="Committed migrations for this private extension schema.",
)
