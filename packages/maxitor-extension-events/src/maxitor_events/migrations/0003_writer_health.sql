ALTER TABLE event_writer_statuses ADD COLUMN refusals BIGINT NOT NULL DEFAULT 0, ADD COLUMN error TEXT NULL;
ALTER TABLE event_writer_statuses ALTER COLUMN refusals DROP DEFAULT;
COMMENT ON COLUMN event_writer_statuses.refusals IS 'Total final refusals.';
COMMENT ON COLUMN event_writer_statuses.error IS 'Active safe transport error. NULL after recovery.';
