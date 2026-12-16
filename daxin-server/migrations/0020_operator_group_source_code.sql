-- Preserve imported group numbers independently from the local primary key.
-- Native groups keep both source columns NULL; no number generator is defined.
BEGIN;
ALTER TABLE operator_groups ADD COLUMN source_end TEXT;
ALTER TABLE operator_groups ADD COLUMN source_group_id BIGINT;
ALTER TABLE operator_groups ADD CONSTRAINT operator_group_source_pair CHECK (
    (source_end IS NULL AND source_group_id IS NULL)
    OR (source_end IS NOT NULL AND source_end IN ('admin', 'agent')
        AND source_group_id IS NOT NULL AND source_group_id > 0)
);
ALTER TABLE operator_groups ADD CONSTRAINT operator_group_source_unique
    UNIQUE (source_end, source_group_id);
INSERT INTO schema_migrations (version, note)
VALUES ('0020_operator_group_source_code.sql', 'preserve imported operator group numbers')
ON CONFLICT (version) DO NOTHING;
COMMIT;
