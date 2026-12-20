"""Outcome of the requested local change."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_operation_states = Table(
    "reference_operation_states",
    MetaData(),
    Column("state", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("state", name="reference_operation_states_pk"),
    comment="Outcome of the requested local change.",
)

SEED = """INSERT INTO reference_operation_states (state, is_obsolete, created_at, updated_at) VALUES
('prepared', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('saved', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('cancelled', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
