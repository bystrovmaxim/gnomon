"""Whether this installation accepts local reference writes."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_admission_states = Table(
    "reference_admission_states",
    MetaData(),
    Column("state", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("state", name="reference_admission_states_pk"),
    comment="Whether this installation accepts local reference writes.",
)

SEED = """INSERT INTO reference_admission_states (state, is_obsolete, created_at, updated_at) VALUES
('held', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('open', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
