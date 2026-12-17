CREATE TABLE channel_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE channel_codes IS 'Closed event channel dictionary.';
COMMENT ON COLUMN channel_codes.code IS 'Stable event channel code.';
COMMENT ON COLUMN channel_codes.display_name IS 'English label for this code.';
COMMENT ON COLUMN channel_codes.is_obsolete IS 'Whether new records must stop using this code.';
COMMENT ON COLUMN channel_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN channel_codes.updated_at IS 'Last change time. NULL until the first update.';

INSERT INTO channel_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('debug', 'Debug', false, CURRENT_TIMESTAMP, NULL),
    ('business', 'Business', false, CURRENT_TIMESTAMP, NULL),
    ('security', 'Security', false, CURRENT_TIMESTAMP, NULL),
    ('compliance', 'Compliance', false, CURRENT_TIMESTAMP, NULL),
    ('error', 'Error', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE level_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE level_codes IS 'Closed event level dictionary.';
COMMENT ON COLUMN level_codes.code IS 'Stable event level code.';
COMMENT ON COLUMN level_codes.display_name IS 'English label for this code.';
COMMENT ON COLUMN level_codes.is_obsolete IS 'Whether new records must stop using this code.';
COMMENT ON COLUMN level_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN level_codes.updated_at IS 'Last change time. NULL until the first update.';

INSERT INTO level_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('info', 'Info', false, CURRENT_TIMESTAMP, NULL),
    ('warning', 'Warning', false, CURRENT_TIMESTAMP, NULL),
    ('critical', 'Critical', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE reason_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE reason_codes IS 'Closed event reason dictionary.';
COMMENT ON COLUMN reason_codes.code IS 'Stable event reason code.';
COMMENT ON COLUMN reason_codes.display_name IS 'English label for this code.';
COMMENT ON COLUMN reason_codes.is_obsolete IS 'Whether new records must stop using this code.';
COMMENT ON COLUMN reason_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN reason_codes.updated_at IS 'Last change time. NULL until the first update.';

INSERT INTO reason_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('invalid_record', 'Invalid record', false, CURRENT_TIMESTAMP, NULL),
    ('invalid_timestamp', 'Invalid timestamp', false, CURRENT_TIMESTAMP, NULL),
    ('unknown_organization', 'Unknown organization', false, CURRENT_TIMESTAMP, NULL),
    ('writer_disabled', 'Writer disabled', false, CURRENT_TIMESTAMP, NULL),
    ('undeclared_event', 'Undeclared event', false, CURRENT_TIMESTAMP, NULL),
    ('invalid_payload', 'Invalid payload', false, CURRENT_TIMESTAMP, NULL),
    ('identity_conflict', 'Identity conflict', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE resolution_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE resolution_codes IS 'Closed event resolution dictionary.';
COMMENT ON COLUMN resolution_codes.code IS 'Stable event resolution code.';
COMMENT ON COLUMN resolution_codes.display_name IS 'English label for this code.';
COMMENT ON COLUMN resolution_codes.is_obsolete IS 'Whether new records must stop using this code.';
COMMENT ON COLUMN resolution_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN resolution_codes.updated_at IS 'Last change time. NULL until the first update.';

INSERT INTO resolution_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('delivered', 'Delivered', false, CURRENT_TIMESTAMP, NULL),
    ('skipped', 'Skipped', false, CURRENT_TIMESTAMP, NULL),
    ('ineligible', 'Ineligible', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE event_acceptances (
    id UUID NOT NULL,
    writer_key TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id)
);
COMMENT ON TABLE event_acceptances IS 'Permanent acceptance identity for a routed event.';
COMMENT ON COLUMN event_acceptances.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_acceptances.writer_key IS 'Authenticated writer.';
COMMENT ON COLUMN event_acceptances.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_acceptances.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_refusals (
    id UUID NOT NULL,
    writer_key TEXT NOT NULL,
    event_id UUID NOT NULL,
    reason_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (writer_key, event_id),
    FOREIGN KEY(reason_code) REFERENCES reason_codes (code)
);
COMMENT ON TABLE event_refusals IS 'Final content-free refusal of one event.';
COMMENT ON COLUMN event_refusals.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_refusals.writer_key IS 'Authenticated writer.';
COMMENT ON COLUMN event_refusals.event_id IS 'Original event identity.';
COMMENT ON COLUMN event_refusals.reason_code IS 'Stable refusal reason.';
COMMENT ON COLUMN event_refusals.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_refusals.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_queues (
    id UUID NOT NULL,
    subscriber_key TEXT NOT NULL,
    organization_id UUID NOT NULL,
    next_position BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (subscriber_key, organization_id),
    CHECK (next_position >= 1)
);
COMMENT ON TABLE event_queues IS 'One subscriber stream per organization.';
COMMENT ON COLUMN event_queues.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_queues.subscriber_key IS 'Subscriber passport identity.';
COMMENT ON COLUMN event_queues.organization_id IS 'Organization that owns this stream.';
COMMENT ON COLUMN event_queues.next_position IS 'Next unused position starting at one.';
COMMENT ON COLUMN event_queues.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_queues.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_queue_heads (
    id UUID NOT NULL,
    event_queue_id UUID NOT NULL,
    acknowledged_mark BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (event_queue_id),
    CHECK (acknowledged_mark >= 1),
    FOREIGN KEY(event_queue_id) REFERENCES event_queues (id)
);
COMMENT ON TABLE event_queue_heads IS 'First unresolved delivery in a queue.';
COMMENT ON COLUMN event_queue_heads.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_queue_heads.event_queue_id IS 'Queue with this head.';
COMMENT ON COLUMN event_queue_heads.acknowledged_mark IS 'First unresolved position or next unused position.';
COMMENT ON COLUMN event_queue_heads.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_queue_heads.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_deliveries (
    id UUID NOT NULL,
    accepted_day DATE NOT NULL,
    event_acceptance_id UUID NOT NULL,
    event_queue_id UUID NOT NULL,
    position BIGINT NOT NULL,
    enabled_since TIMESTAMP WITH TIME ZONE NOT NULL,
    writer_release TEXT NOT NULL,
    event_name TEXT NOT NULL,
    channel_code TEXT NOT NULL,
    level_code TEXT NOT NULL,
    written_at TIMESTAMP WITH TIME ZONE NOT NULL,
    receiver TEXT NOT NULL,
    envelope_kind TEXT NOT NULL,
    body TEXT NOT NULL,
    grant_generation UUID NULL,
    attempts BIGINT NOT NULL,
    next_attempt_at TIMESTAMP WITH TIME ZONE NOT NULL,
    last_error_code TEXT NULL,
    resolved_at TIMESTAMP WITH TIME ZONE NULL,
    resolution_code TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, accepted_day),
    UNIQUE (event_queue_id, position, accepted_day),
    UNIQUE (event_queue_id, event_acceptance_id, accepted_day),
    CHECK (position >= 1 AND attempts >= 0),
    CHECK (envelope_kind IN ('named', 'any', 'journal')),
    CHECK ((envelope_kind = 'journal') = (grant_generation IS NOT NULL)),
    CHECK ((resolved_at IS NULL) = (resolution_code IS NULL)),
    CHECK (resolution_code IN ('delivered', 'skipped', 'ineligible')),
    FOREIGN KEY(event_acceptance_id) REFERENCES event_acceptances (id),
    FOREIGN KEY(event_queue_id) REFERENCES event_queues (id),
    FOREIGN KEY(channel_code) REFERENCES channel_codes (code),
    FOREIGN KEY(level_code) REFERENCES level_codes (code),
    FOREIGN KEY(resolution_code) REFERENCES resolution_codes (code)
)
 PARTITION BY RANGE (accepted_day);
COMMENT ON TABLE event_deliveries IS 'One immutable projected event in a subscriber queue.';
COMMENT ON COLUMN event_deliveries.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_deliveries.accepted_day IS 'UTC acceptance date and partition key.';
COMMENT ON COLUMN event_deliveries.event_acceptance_id IS 'Permanent source acceptance.';
COMMENT ON COLUMN event_deliveries.event_queue_id IS 'Destination queue.';
COMMENT ON COLUMN event_deliveries.position IS 'Immutable position in that queue.';
COMMENT ON COLUMN event_deliveries.enabled_since IS 'Inclusive beginning of the eligible installation period.';
COMMENT ON COLUMN event_deliveries.writer_release IS 'Verified source release.';
COMMENT ON COLUMN event_deliveries.event_name IS 'Source event type.';
COMMENT ON COLUMN event_deliveries.channel_code IS 'Original channel.';
COMMENT ON COLUMN event_deliveries.level_code IS 'Original severity.';
COMMENT ON COLUMN event_deliveries.written_at IS 'Time at the source.';
COMMENT ON COLUMN event_deliveries.receiver IS 'Reviewed receiver path.';
COMMENT ON COLUMN event_deliveries.envelope_kind IS 'Selected input contract.';
COMMENT ON COLUMN event_deliveries.body IS 'Sanitized immutable input for this subscriber.';
COMMENT ON COLUMN event_deliveries.grant_generation IS 'Approval generation. NULL for ordinary delivery.';
COMMENT ON COLUMN event_deliveries.attempts IS 'Number of attempts.';
COMMENT ON COLUMN event_deliveries.next_attempt_at IS 'Earliest next attempt.';
COMMENT ON COLUMN event_deliveries.last_error_code IS 'Last failed attempt code. NULL before a failure.';
COMMENT ON COLUMN event_deliveries.resolved_at IS 'Resolution time. NULL while pending.';
COMMENT ON COLUMN event_deliveries.resolution_code IS 'Disposition. NULL while pending.';
COMMENT ON COLUMN event_deliveries.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_deliveries.updated_at IS 'Last change time. NULL until the first update.';
CREATE INDEX event_due_heads ON event_deliveries (next_attempt_at, event_queue_id) WHERE resolved_at IS NULL;
CREATE INDEX event_pending_positions ON event_deliveries (event_queue_id, position) WHERE resolved_at IS NULL;

CREATE TABLE event_skips (
    id UUID NOT NULL,
    event_queue_id UUID NOT NULL,
    position BIGINT NOT NULL,
    event_id UUID NOT NULL,
    actor_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (event_queue_id, position),
    FOREIGN KEY(event_queue_id) REFERENCES event_queues (id)
);
COMMENT ON TABLE event_skips IS 'Compliance record for one skipped queue position.';
COMMENT ON COLUMN event_skips.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_skips.event_queue_id IS 'Queue of the skipped event.';
COMMENT ON COLUMN event_skips.position IS 'Skipped position.';
COMMENT ON COLUMN event_skips.event_id IS 'Skipped event identity.';
COMMENT ON COLUMN event_skips.actor_id IS 'Administrator who skipped the event.';
COMMENT ON COLUMN event_skips.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_skips.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_writer_statuses (
    id UUID NOT NULL,
    writer_key TEXT NOT NULL,
    process_id TEXT NOT NULL,
    pending_bytes BIGINT NOT NULL,
    oldest_pending_at TIMESTAMP WITH TIME ZONE NULL,
    write_error_at TIMESTAMP WITH TIME ZONE NULL,
    limit_refused_at TIMESTAMP WITH TIME ZONE NULL,
    reported_at TIMESTAMP WITH TIME ZONE NOT NULL,
    failures BIGINT NOT NULL,
    limit_refusals BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (writer_key, process_id)
);
COMMENT ON TABLE event_writer_statuses IS 'Latest process health report without payloads.';
COMMENT ON COLUMN event_writer_statuses.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_writer_statuses.writer_key IS 'Verified writer.';
COMMENT ON COLUMN event_writer_statuses.process_id IS 'Reporting process.';
COMMENT ON COLUMN event_writer_statuses.pending_bytes IS 'Pending canonical bytes.';
COMMENT ON COLUMN event_writer_statuses.oldest_pending_at IS 'Oldest pending time. NULL when empty.';
COMMENT ON COLUMN event_writer_statuses.write_error_at IS 'Last error time. NULL before failure.';
COMMENT ON COLUMN event_writer_statuses.limit_refused_at IS 'Last limit refusal. NULL until observed.';
COMMENT ON COLUMN event_writer_statuses.reported_at IS 'Time of the sample.';
COMMENT ON COLUMN event_writer_statuses.failures IS 'Total failed writes.';
COMMENT ON COLUMN event_writer_statuses.limit_refusals IS 'Total limit refusals.';
COMMENT ON COLUMN event_writer_statuses.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_writer_statuses.updated_at IS 'Last change time. NULL until the first update.';

CREATE TABLE event_rate_windows (
    id UUID NOT NULL,
    writer_key TEXT NOT NULL,
    window_start TIMESTAMP WITH TIME ZONE NOT NULL,
    accepted_count BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (writer_key),
    CHECK (accepted_count >= 0)
);
COMMENT ON TABLE event_rate_windows IS 'Shared fixed-duration allowance across processes of one writer.';
COMMENT ON COLUMN event_rate_windows.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_rate_windows.writer_key IS 'Authenticated writer.';
COMMENT ON COLUMN event_rate_windows.window_start IS 'Inclusive start of this allowance.';
COMMENT ON COLUMN event_rate_windows.accepted_count IS 'Number of reserved new events.';
COMMENT ON COLUMN event_rate_windows.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_rate_windows.updated_at IS 'Last change time. NULL until the first update.';

INSERT INTO event_refusals (id, writer_key, event_id, reason_code, created_at)
SELECT gen_random_uuid(), writer_key, id, reason, created_at FROM event_submissions WHERE reason IS NOT NULL;
