"""Reasons for a reviewed attempt to settle an abandoned reservation."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_reason_codes = Table(
    "reference_reason_codes",
    MetaData(),
    Column("code", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("code", name="reference_reason_codes_pk"),
    comment="Reasons for a reviewed attempt to settle an abandoned reservation.",
)

SEED = """INSERT INTO reference_reason_codes (code, is_obsolete, created_at, updated_at) VALUES
('abandoned', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('interrupted', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('cancelled', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
