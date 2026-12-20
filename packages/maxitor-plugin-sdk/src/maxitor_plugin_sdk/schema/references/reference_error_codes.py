"""Safe diagnostic classifications for scheduling and verification."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_error_codes = Table(
    "reference_error_codes",
    MetaData(),
    Column("code", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("code", name="reference_error_codes_pk"),
    comment="Safe diagnostic classifications for scheduling and verification.",
)

SEED = """INSERT INTO reference_error_codes (code, is_obsolete, created_at, updated_at) VALUES
('owner_unavailable', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('access_denied', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('reference_slot_conflict', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('reference_conflict', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('target_unavailable', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('evidence_missing', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('interrupted', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
