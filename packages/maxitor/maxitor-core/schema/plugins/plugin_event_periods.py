"""Effective coverage is scoped to an ordered installation pair and a concrete event input."""

from schema.plugins.channel_codes import channel_codes
from schema.plugins.event_tables import installation, record
from schema.plugins.level_codes import level_codes
from sqlalchemy import (
    UUID,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint

SUBSCRIBER = "subscriber_organization_plugin_id"
PROVIDER = "provider_organization_plugin_id"
MATCH = ("organization_id", PROVIDER, SUBSCRIBER, "event_name", "channel_code", "level_code", "full_input")

plugin_event_periods = record(
    "plugin_event_periods",
    "One uninterrupted period of optional event coverage.",
    Column("organization_id", UUID, nullable=False, comment="Organization shared by both installations."),
    Column(SUBSCRIBER, UUID, nullable=False, comment="Installation receiving the event."),
    Column(PROVIDER, UUID, nullable=False, comment="Installation publishing the event."),
    Column("channel_code", Text, ForeignKey(channel_codes.c.code), nullable=False, comment="Selected channel from channel_codes."),
    Column("level_code", Text, ForeignKey(level_codes.c.code), nullable=False, comment="Selected level from level_codes."),
    Column("event_name", Text, nullable=False, comment="Canonical local event name of the provider."),
    Column("full_input", Boolean, nullable=False, comment="True for full input from an event-name wildcard, false for a named projection."),
    Column("started_at", DateTime(timezone=True), nullable=False, comment="Inclusive start of effective coverage."),
    Column("ended_at", DateTime(timezone=True), nullable=True, comment="Exclusive end. NULL while open."),
    Column("revoked_at", DateTime(timezone=True), nullable=True, comment="Core-confirmed loss at the end. NULL for ordinary changes."),
    Column("reconciled_at", DateTime(timezone=True), nullable=True, comment="Durable closure acknowledged. NULL before acknowledgement or without revocation."),
    *(ForeignKeyConstraint(["organization_id", role], [installation.c.organization_id, installation.c.id])
      for role in (SUBSCRIBER, PROVIDER)),
    CheckConstraint(f"{SUBSCRIBER} <> {PROVIDER}"),
    CheckConstraint("ended_at IS NULL OR started_at < ended_at"),
    CheckConstraint("revoked_at IS NULL OR (ended_at IS NOT NULL AND revoked_at = ended_at)"),
    CheckConstraint("reconciled_at IS NULL OR (revoked_at IS NOT NULL AND reconciled_at >= revoked_at)"),
    ExcludeConstraint(*((column, "=") for column in MATCH), (text("tstzrange(started_at, ended_at, '[)')"), "&&"), using="gist"),
    Index("plugin_event_periods_open", *MATCH, unique=True, postgresql_where=text("ended_at IS NULL"),
          info={"description": "Find current recipients by provider and concrete match."}),
    Index("plugin_event_periods_subscriber", "organization_id", SUBSCRIBER, PROVIDER, "started_at",
          info={"description": "Find the latest periods for a subscriber and provider."}),
    Index("plugin_event_periods_unconfirmed", "organization_id", "revoked_at",
          postgresql_where=text("revoked_at IS NOT NULL AND reconciled_at IS NULL"),
          info={"description": "Retry unacknowledged selective closures."}),
)

GRANTS = """GRANT SELECT, INSERT (id, organization_id, subscriber_organization_plugin_id, provider_organization_plugin_id,
    channel_code, level_code, event_name, full_input, started_at, created_at),
    UPDATE (ended_at, updated_at) ON plugin_event_periods TO maxitor_installer;

CREATE FUNCTION check_event_period_end() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.ended_at IS NOT NULL OR NEW.ended_at IS NULL THEN
        RAISE EXCEPTION 'a period can only be closed once' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER event_period_end BEFORE UPDATE OF ended_at ON plugin_event_periods
    FOR EACH ROW EXECUTE FUNCTION check_event_period_end();
"""
