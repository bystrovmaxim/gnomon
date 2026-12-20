"""Immutable kind of change requested on a source slot."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_action_codes = Table(
    "reference_action_codes",
    MetaData(),
    Column("code", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("code", name="reference_action_codes_pk"),
    comment="Immutable kind of change requested on a source slot.",
)

SEED = """INSERT INTO reference_action_codes (code, is_obsolete, created_at, updated_at) VALUES
('attach', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('replace', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('detach', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
