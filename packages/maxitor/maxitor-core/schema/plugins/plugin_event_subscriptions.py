"""A receiver selector and its evidence in passport order."""

from schema.plugins.event_tables import record, release_key
from sqlalchemy import Boolean, CheckConstraint, Column, Index, Integer, Text, UniqueConstraint

plugin_event_subscriptions = record(
    "plugin_event_subscriptions",
    "One ordinary event subscription of a release.",
    release_key(),
    Column("ordinal", Integer, nullable=False, comment="Zero-based position of the declaration."),
    Column("writer_key", Text, nullable=False, comment="Core or direct writer identity."),
    Column("receiver", Text, nullable=False, comment="Registered receiver path relative to the plugin API."),
    Column(
        "receiver_schema", Text, nullable=False, comment="Canonical JSON of the receiver action, roles and envelope."
    ),
    Column("any_event", Boolean, nullable=False, comment="Accept current and future event names."),
    Column("any_channel", Boolean, nullable=False, comment="Accept current and future channels."),
    Column("any_level", Boolean, nullable=False, comment="Accept current and future levels."),
    UniqueConstraint("plugin_version_id", "ordinal"),
    CheckConstraint("ordinal >= 0"),
)
Index(
    "plugin_event_subscriptions_by_writer",
    plugin_event_subscriptions.c.writer_key,
    info={"description": "Find subscribers affected by a release."},
)
