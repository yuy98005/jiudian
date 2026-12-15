BEGIN;

CREATE TABLE IF NOT EXISTS follow_bet_settings (
    id BIGSERIAL PRIMARY KEY,
    owner_id BIGINT NOT NULL REFERENCES accounts(member_id),
    name VARCHAR(16) NOT NULL,
    rate INTEGER NOT NULL CHECK (rate BETWEEN 1 AND 999999),
    orientation SMALLINT NOT NULL CHECK (orientation IN (1, 2)),
    targets JSONB NOT NULL,
    games JSONB NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT false,
    revision BIGINT NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS follow_bet_settings_owner ON follow_bet_settings (owner_id) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS follow_bet_settings_targets ON follow_bet_settings USING GIN (targets) WHERE enabled AND deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS follow_bet_members (
    setting_id BIGINT NOT NULL REFERENCES follow_bet_settings(id),
    member_id BIGINT NOT NULL REFERENCES accounts(member_id),
    dispatch_rate NUMERIC NOT NULL CHECK (dispatch_rate BETWEEN 0 AND 100),
    disabled BOOLEAN NOT NULL DEFAULT false,
    position SMALLINT NOT NULL CHECK (position BETWEEN 0 AND 4),
    PRIMARY KEY (setting_id, member_id)
);

CREATE TABLE IF NOT EXISTS follow_bet_logs (
    id BIGSERIAL PRIMARY KEY,
    setting_id BIGINT NOT NULL REFERENCES follow_bet_settings(id),
    setting_name VARCHAR(16) NOT NULL,
    revision BIGINT NOT NULL DEFAULT 0,
    game_id INTEGER NOT NULL DEFAULT 0,
    source_bet_id BIGINT REFERENCES bets(id),
    member_id BIGINT REFERENCES accounts(member_id),
    kind TEXT NOT NULL CHECK (kind IN ('status','pending','generated','rejected')),
    before_status TEXT NOT NULL,
    after_status TEXT NOT NULL,
    description TEXT NOT NULL,
    bet_ids JSONB,
    attempts INTEGER NOT NULL DEFAULT 0,
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_bet_id, setting_id, member_id)
);
CREATE INDEX IF NOT EXISTS follow_bet_logs_pending ON follow_bet_logs (available_at, id) WHERE kind = 'pending';
CREATE INDEX IF NOT EXISTS follow_bet_logs_history ON follow_bet_logs (setting_id, game_id, created_at DESC, id DESC);

ALTER TABLE bets ADD COLUMN IF NOT EXISTS follow_bet_source_id BIGINT REFERENCES bets(id);
ALTER TABLE follow_bet_settings OWNER TO daxin;
ALTER TABLE follow_bet_members OWNER TO daxin;
ALTER TABLE follow_bet_logs OWNER TO daxin;

INSERT INTO schema_migrations (version, note)
VALUES ('0019_followbet.sql', 'same-site follow settings, allocations, and durable copy audit')
ON CONFLICT (version) DO NOTHING;
COMMIT;
