CREATE TABLE observations (
    id uuid PRIMARY KEY NOT NULL,
    core_version text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL
);
COMMENT ON TABLE observations IS 'One observation on entry to each probe binding.';
COMMENT ON COLUMN observations.id IS 'Unique identity of this observation.';
COMMENT ON COLUMN observations.core_version IS 'Running release reported by the private read.';
COMMENT ON COLUMN observations.created_at IS 'Time the version was observed.';
COMMENT ON COLUMN observations.updated_at IS 'Last change time. NULL until an update.';
