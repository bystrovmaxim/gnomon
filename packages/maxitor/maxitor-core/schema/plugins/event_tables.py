"""Common PostgreSQL identity, service columns and half-open histories for plugin release facts."""

from typing import Any

from sqlalchemy import UUID, Column, Computed, DateTime, ForeignKey, Index, MetaData, PrimaryKeyConstraint, Table, Text
from sqlalchemy.dialects.postgresql import TSTZRANGE, ExcludeConstraint

metadata = MetaData(schema="plugins")
# Earlier migrations own these keys. They participate in FK resolution only.
version = Table("plugin_version", metadata, Column("id", UUID, primary_key=True))
installation = Table(
    "organization_plugin",
    metadata,
    Column("organization_id", UUID, primary_key=True),
    Column("id", UUID, primary_key=True),
)
actor = Table("user", metadata, Column("organization_id", UUID, primary_key=True), Column("id", UUID, primary_key=True))


def timestamps() -> tuple[Column[Any], Column[Any]]:
    return (
        Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the row was recorded."),
        Column(
            "updated_at",
            DateTime(timezone=True),
            nullable=True,
            comment="Time of last change. NULL until the first update.",
        ),
    )


def release_key() -> Column[Any]:
    return Column(
        "plugin_version_id",
        UUID,
        ForeignKey(version.c.id),
        nullable=False,
        comment="Release in plugin_version that owns this declaration.",
    )


def record(name: str, meaning: str, *fields: Any) -> Table:
    return Table(
        name,
        metadata,
        Column("id", UUID, nullable=False, primary_key=True, comment="Stable record identity."),
        *fields,
        *timestamps(),
        comment=meaning,
    )


def history(current: Table) -> Table:
    """Project every business column with the same type and meaning, without live FKs."""
    name = current.name.removesuffix("s") + "_versions"
    period = Table(
        name,
        metadata,
        Column("id", UUID, nullable=False, comment=f"Stable row identity from {current.name}."),
        Column("valid_from_at", DateTime(timezone=True), nullable=False, comment="Inclusive opening time."),
        Column("valid_to_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL while open."),
        Column(
            "valid_during",
            TSTZRANGE,
            Computed("tstzrange(valid_from_at, valid_to_at)", persisted=True),
            nullable=False,
            comment="Half-open validity interval.",
        ),
        Column("author_id", UUID, nullable=True, comment="Opening actor. NULL for a system operation."),
        Column("operation", Text, nullable=False, comment="Operation that opened this interval."),
        Column("closed_by", UUID, nullable=True, comment="Closing actor. NULL while open or for a system operation."),
        Column("closed_operation", Text, nullable=True, comment="Closing operation. NULL while open."),
        *(
            Column(item.name, item.type, nullable=item.nullable, comment=item.comment)
            for item in current.c
            if item.name != "id"
        ),
        PrimaryKeyConstraint("id", "valid_from_at"),
        ExcludeConstraint(("id", "="), ("valid_during", "&&"), name=name + "_no_overlap", using="gist"),
        comment=f"History of {current.name}.",
    )
    Index(
        name + "_open",
        period.c.id,
        unique=True,
        postgresql_where=period.c.valid_to_at.is_(None),
        info={"description": "At most one open interval per record."},
    )
    return period
