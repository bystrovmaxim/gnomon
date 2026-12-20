"""Protection of one generation for its complete lifetime."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

protected_reference_states = Table(
    "protected_reference_states",
    MetaData(),
    Column("state", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("state", name="protected_reference_states_pk"),
    comment="Protection of one generation for its complete lifetime.",
)

SEED = """INSERT INTO protected_reference_states (state, is_obsolete, created_at, updated_at) VALUES
('reserved', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('confirmed', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('cancelled', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('released', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
