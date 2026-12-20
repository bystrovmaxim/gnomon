"""Immutable owner decisions on exact requests."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_outcome_codes = Table(
    "reference_outcome_codes",
    MetaData(),
    Column("code", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("code", name="reference_outcome_codes_pk"),
    comment="Immutable owner decisions on exact requests.",
)

SEED = """INSERT INTO reference_outcome_codes (code, is_obsolete, created_at, updated_at) VALUES
('reserved', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('confirmed', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('cancelled', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('released', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('refused', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
