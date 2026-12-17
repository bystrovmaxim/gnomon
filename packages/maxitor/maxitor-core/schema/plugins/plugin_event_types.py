"""Typed catalog independent of public offers."""

from schema.plugins.event_tables import record, release_key
from sqlalchemy import Column, Text, UniqueConstraint

plugin_event_types = record(
    "plugin_event_types",
    "One typed organization event per plugin version.",
    release_key(),
    Column("name", Text, nullable=False, comment="Event name unique within its writer."),
    Column("payload_schema", Text, nullable=False, comment="Canonical JSON contract of the serialized payload."),
    Column("schema_digest", Text, nullable=False, comment="SHA-256 of the canonical payload contract."),
    UniqueConstraint("plugin_version_id", "name"),
)
