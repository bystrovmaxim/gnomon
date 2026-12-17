CREATE TABLE event_service_keys (
    id UUID NOT NULL,
    process_name TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (process_name),
    UNIQUE (key_hash),
    CHECK (process_name IN ('installer', 'runner', 'worker')),
    CHECK (key_hash ~ '^[0-9a-f]{64}$')
);
COMMENT ON TABLE event_service_keys IS 'Current verifier for one core event process.';
COMMENT ON COLUMN event_service_keys.id IS 'Stable identity assigned before insertion.';
COMMENT ON COLUMN event_service_keys.process_name IS 'Core writer process.';
COMMENT ON COLUMN event_service_keys.key_hash IS 'SHA-256 digest of the process key.';
COMMENT ON COLUMN event_service_keys.revoked_at IS 'Revocation time. NULL while active.';
COMMENT ON COLUMN event_service_keys.created_at IS 'Creation time of this record.';
COMMENT ON COLUMN event_service_keys.updated_at IS 'Last change time. NULL until the first update.';
