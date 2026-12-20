CREATE TABLE plugin_event_periods (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    subscriber_organization_plugin_id UUID NOT NULL,
    provider_organization_plugin_id UUID NOT NULL,
    channel_code TEXT NOT NULL,
    level_code TEXT NOT NULL,
    event_name TEXT NOT NULL,
    full_input BOOLEAN NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE NULL,
    revoked_at TIMESTAMP WITH TIME ZONE NULL,
    reconciled_at TIMESTAMP WITH TIME ZONE NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(organization_id, subscriber_organization_plugin_id) REFERENCES organization_plugin (organization_id, id),
    FOREIGN KEY(organization_id, provider_organization_plugin_id) REFERENCES organization_plugin (organization_id, id),
    CHECK (subscriber_organization_plugin_id <> provider_organization_plugin_id),
    CHECK (ended_at IS NULL OR started_at < ended_at),
    CHECK (revoked_at IS NULL OR (ended_at IS NOT NULL AND revoked_at = ended_at)),
    CHECK (reconciled_at IS NULL OR (revoked_at IS NOT NULL AND reconciled_at >= revoked_at)),
    EXCLUDE USING gist (organization_id WITH =, provider_organization_plugin_id WITH =, subscriber_organization_plugin_id WITH =, event_name WITH =, channel_code WITH =, level_code WITH =, full_input WITH =, tstzrange(started_at, ended_at, '[)') WITH &&),
    FOREIGN KEY(channel_code) REFERENCES channel_codes (code),
    FOREIGN KEY(level_code) REFERENCES level_codes (code)
);
COMMENT ON TABLE plugin_event_periods IS 'One uninterrupted period of optional event coverage.';
COMMENT ON COLUMN plugin_event_periods.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_periods.organization_id IS 'Organization shared by both installations.';
COMMENT ON COLUMN plugin_event_periods.subscriber_organization_plugin_id IS 'Installation receiving the event.';
COMMENT ON COLUMN plugin_event_periods.provider_organization_plugin_id IS 'Installation publishing the event.';
COMMENT ON COLUMN plugin_event_periods.channel_code IS 'Selected channel from channel_codes.';
COMMENT ON COLUMN plugin_event_periods.level_code IS 'Selected level from level_codes.';
COMMENT ON COLUMN plugin_event_periods.event_name IS 'Canonical local event name of the provider.';
COMMENT ON COLUMN plugin_event_periods.full_input IS 'True for full input from an event-name wildcard, false for a named projection.';
COMMENT ON COLUMN plugin_event_periods.started_at IS 'Inclusive start of effective coverage.';
COMMENT ON COLUMN plugin_event_periods.ended_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_periods.revoked_at IS 'Core-confirmed loss at the end. NULL for ordinary changes.';
COMMENT ON COLUMN plugin_event_periods.reconciled_at IS 'Durable closure acknowledged. NULL before acknowledgement or without revocation.';
COMMENT ON COLUMN plugin_event_periods.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_periods.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_periods_open ON plugin_event_periods (organization_id, provider_organization_plugin_id, subscriber_organization_plugin_id, event_name, channel_code, level_code, full_input) WHERE ended_at IS NULL;
COMMENT ON INDEX plugin_event_periods_open IS 'Find current recipients by provider and concrete match.';
CREATE INDEX plugin_event_periods_subscriber ON plugin_event_periods (organization_id, subscriber_organization_plugin_id, provider_organization_plugin_id, started_at);
COMMENT ON INDEX plugin_event_periods_subscriber IS 'Find the latest periods for a subscriber and provider.';
CREATE INDEX plugin_event_periods_unconfirmed ON plugin_event_periods (organization_id, revoked_at) WHERE revoked_at IS NOT NULL AND reconciled_at IS NULL;
COMMENT ON INDEX plugin_event_periods_unconfirmed IS 'Retry unacknowledged selective closures.';

GRANT SELECT, INSERT (id, organization_id, subscriber_organization_plugin_id, provider_organization_plugin_id,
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
