"""Current private table of the probe domain."""

from sqlalchemy import UUID, Column, DateTime, MetaData, Table, Text

observations = Table(
    "observations",
    MetaData(schema="ext_probe"),
    Column("id", UUID, primary_key=True, nullable=False, comment="Unique identity of this observation."),
    Column("core_version", Text, nullable=False, comment="Running release reported by the private read."),
    Column("label", Text, nullable=True, comment="Operator label. NULL for observations made before 1.1."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="Time the version was observed."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="Last change time. NULL until an update."),
    comment="One observation on entry to each probe binding.",
)
