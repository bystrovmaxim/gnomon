"""Operations on a specific attachment."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_step_codes = Table(
    "reference_step_codes",
    MetaData(),
    Column("code", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("code", name="reference_step_codes_pk"),
    comment="Operations on a specific attachment.",
)

SEED = """INSERT INTO reference_step_codes (code, is_obsolete, created_at, updated_at) VALUES
('reserve', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('confirm', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('cancel', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('release', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
