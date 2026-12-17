"""Approval history bound to an exact installation, release and digest."""

from schema.plugins.event_tables import actor, installation, record, release_key
from sqlalchemy import UUID, CheckConstraint, Column, DateTime, ForeignKeyConstraint, Index, Text, UniqueConstraint

organization_journal_grants = record(
    "organization_journal_grants",
    "An administrator's approval of one organization journal release.",
    Column(
        "organization_id",
        UUID,
        nullable=False,
        comment="Organization of the referenced organization_plugin installation.",
    ),
    Column("organization_plugin_id", UUID, nullable=False, comment="Installation from organization_plugin."),
    release_key(),
    Column("approved_by", UUID, nullable=False, comment="Administrator in the organization's user table."),
    Column("ended_by", UUID, nullable=True, comment="Closing user in this organization. NULL while open."),
    Column("wheel_digest", Text, nullable=False, comment="SHA-256 of the approved wheel."),
    Column("generation", UUID, nullable=False, comment="Unique approval generation."),
    Column(
        "started_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of continuous journal access."
    ),
    Column("ended_at", DateTime(timezone=True), nullable=True, comment="Exclusive end of access. NULL while open."),
    ForeignKeyConstraint(
        ["organization_id", "organization_plugin_id"], [installation.c.organization_id, installation.c.id]
    ),
    ForeignKeyConstraint(["organization_id", "approved_by"], [actor.c.organization_id, actor.c.id]),
    ForeignKeyConstraint(["organization_id", "ended_by"], [actor.c.organization_id, actor.c.id]),
    UniqueConstraint("generation"),
    CheckConstraint("wheel_digest ~ '^[0-9a-f]{64}$'"),
    CheckConstraint("(ended_at IS NULL) = (ended_by IS NULL) AND (ended_at IS NULL OR ended_at >= started_at)"),
)
Index(
    "one_open_journal_per_organization",
    organization_journal_grants.c.organization_id,
    unique=True,
    postgresql_where=organization_journal_grants.c.ended_at.is_(None),
    info={"description": "Only one current journal approval in an organization."},
)
