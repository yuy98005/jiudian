BEGIN;
ALTER TABLE accounts ADD COLUMN plate_pending BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE member_plate_receipts (
    member_id BIGINT NOT NULL REFERENCES accounts(member_id),
    version BIGINT NOT NULL CHECK (version > 0),
    request_id VARCHAR(64) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    result JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (member_id, version),
    UNIQUE (member_id, request_id)
);
ALTER TABLE member_plate_receipts OWNER TO daxin;
INSERT INTO schema_migrations (version, note)
VALUES ('0021_member_plate.sql', 'member plate sync receipts and pending settlement guard');
COMMIT;
