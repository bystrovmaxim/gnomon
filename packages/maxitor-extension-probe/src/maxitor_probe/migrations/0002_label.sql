ALTER TABLE observations ADD COLUMN label text NULL;
COMMENT ON COLUMN observations.label IS 'Operator label. NULL for observations made before 1.1.';
