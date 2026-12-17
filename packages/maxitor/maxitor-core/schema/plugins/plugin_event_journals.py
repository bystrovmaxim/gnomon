"""Reserved journal declaration. Access requires a separate grant."""

from schema.plugins.event_tables import record, release_key
from sqlalchemy import CheckConstraint, Column, Text, UniqueConstraint

plugin_event_journals = record(
    "plugin_event_journals",
    "Protected journal receiver requested by a reviewed release.",
    release_key(),
    Column("scope", Text, nullable=False, comment="Organization journal scope."),
    Column("receiver", Text, nullable=False, comment="Journal receiver path relative to the plugin API."),
    Column(
        "receiver_schema",
        Text,
        nullable=False,
        comment="Canonical JSON of the protected receiver action, roles and envelope.",
    ),
    CheckConstraint("scope = 'organization'"),
    UniqueConstraint("plugin_version_id"),
)
