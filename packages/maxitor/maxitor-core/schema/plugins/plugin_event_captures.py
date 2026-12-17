"""Capture coverage is independent of an empty catalog."""

from schema.plugins.event_tables import record, release_key
from sqlalchemy import CheckConstraint, Column, Integer, Text, UniqueConstraint

plugin_event_captures = record(
    "plugin_event_captures",
    "Capture support verified for a plugin release.",
    release_key(),
    Column("capture_format", Integer, nullable=False, comment="Supported capture protocol version."),
    Column("catalog_digest", Text, nullable=False, comment="SHA-256 of the verified organization catalog."),
    CheckConstraint("capture_format > 0"),
    UniqueConstraint("plugin_version_id"),
)
