CREATE TABLE event_submissions (
    id UUID NOT NULL,
    position BIGINT GENERATED ALWAYS AS IDENTITY,
    writer_key TEXT NOT NULL,
    writer_release TEXT NOT NULL,
    record TEXT NULL,
    reason TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT refusal_without_record CHECK (reason IS NULL OR record IS NULL),
    UNIQUE (position)
);
COMMENT ON TABLE event_submissions IS 'One durable intake decision per event.';
COMMENT ON COLUMN event_submissions.id IS 'Event identity assigned by the originating action logger.';
COMMENT ON COLUMN event_submissions.position IS 'Intake order with gaps allowed after retries.';
COMMENT ON COLUMN event_submissions.writer_key IS 'Verified plugin passport id or core.';
COMMENT ON COLUMN event_submissions.writer_release IS 'Verified release of the writer.';
COMMENT ON COLUMN event_submissions.record IS 'Sanitized pending record. NULL on refusal or after routing.';
COMMENT ON COLUMN event_submissions.reason IS 'Permanent refusal code. NULL on acceptance.';
COMMENT ON COLUMN event_submissions.created_at IS 'Time the intake decision was made.';
COMMENT ON COLUMN event_submissions.updated_at IS 'Last change time. NULL until an update.';
