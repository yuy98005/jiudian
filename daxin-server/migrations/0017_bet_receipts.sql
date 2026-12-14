CREATE TABLE IF NOT EXISTS bet_receipts (
    member_id BIGINT NOT NULL REFERENCES accounts(member_id),
    operation_id VARCHAR(64) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    outcome JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (member_id, operation_id)
);

ALTER TABLE bet_receipts OWNER TO daxin;
INSERT INTO schema_migrations (version, note)
VALUES ('0017_bet_receipts.sql', 'per-member submission receipts')
ON CONFLICT (version) DO NOTHING;
