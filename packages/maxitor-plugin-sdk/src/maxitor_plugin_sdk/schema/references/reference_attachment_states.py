"""The lifecycle of one generation of a link."""

from sqlalchemy import Boolean, Column, DateTime, MetaData, PrimaryKeyConstraint, Table, Text

reference_attachment_states = Table(
    "reference_attachment_states",
    MetaData(),
    Column("state", Text, nullable=False, comment="Stable value used by the local reference protocol."),
    Column("is_obsolete", Boolean, nullable=False, comment="Whether this value is retired for new records."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the writer created the record."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Time of the last change. NULL until the first update."),
    PrimaryKeyConstraint("state", name="reference_attachment_states_pk"),
    comment="The lifecycle of one generation of a link.",
)

SEED = """INSERT INTO reference_attachment_states (state, is_obsolete, created_at, updated_at) VALUES
('proposed', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('current', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('abandoned', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL),
('removed', false, TIMESTAMPTZ '2026-12-20 00:00:00+00', NULL)"""
