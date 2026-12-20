INSERT INTO resolution_codes (code, display_name, is_obsolete, created_at, updated_at)
VALUES ('revoked', 'Access revoked', false, CURRENT_TIMESTAMP, NULL);
DO $migration$
DECLARE old_check name;
BEGIN
    SELECT conname INTO STRICT old_check FROM pg_constraint
    JOIN pg_attribute ON attrelid = conrelid AND conkey = ARRAY[attnum]
    WHERE conrelid = 'event_deliveries'::regclass AND contype = 'c' AND attname = 'resolution_code';
    EXECUTE format('ALTER TABLE event_deliveries DROP CONSTRAINT %I', old_check);
END $migration$;
ALTER TABLE event_deliveries ADD COLUMN optional_period_id UUID NULL;
COMMENT ON COLUMN event_deliveries.optional_period_id IS 'Optional coverage identity. NULL for required, core and journal copies.';
ALTER TABLE event_deliveries ADD COLUMN attempt_id UUID NULL;
COMMENT ON COLUMN event_deliveries.attempt_id IS 'Outstanding dispatch identity. NULL when no attempt awaits settlement.';
ALTER TABLE event_deliveries ADD COLUMN last_failed_delivery_at TIMESTAMP WITH TIME ZONE NULL;
COMMENT ON COLUMN event_deliveries.last_failed_delivery_at IS 'Time of a failed send. NULL without evidence of a send failure.';
ALTER TABLE event_deliveries ADD CONSTRAINT delivery_resolution CHECK (resolution_code IN ('delivered', 'skipped', 'ineligible', 'revoked'));
ALTER TABLE event_deliveries ADD CONSTRAINT delivery_scope CHECK (optional_period_id IS NULL OR grant_generation IS NULL);
ALTER TABLE event_deliveries ADD CONSTRAINT delivery_revocation CHECK (resolution_code <> 'revoked' OR optional_period_id IS NOT NULL);
ALTER TABLE event_deliveries ADD CONSTRAINT delivery_attempt CHECK (resolution_code IS NULL OR attempt_id IS NULL);
CREATE INDEX event_pending_periods ON event_deliveries (event_queue_id, optional_period_id, position) WHERE resolution_code IS NULL AND optional_period_id IS NOT NULL;
UPDATE event_deliveries SET last_failed_delivery_at = updated_at
WHERE attempts > 0 AND resolved_at IS NULL AND updated_at IS NOT NULL
  AND last_error_code IN ('timeout', 'invalid_receipt', 'receiver_unavailable');
