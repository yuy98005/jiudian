BEGIN;

CREATE TABLE waybet_settings (
    id BIGSERIAL PRIMARY KEY,
    member_id BIGINT NOT NULL REFERENCES accounts(member_id),
    game_id INTEGER NOT NULL,
    kind SMALLINT NOT NULL CHECK (kind BETWEEN 1 AND 5),
    config JSONB NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT false,
    revision INTEGER NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ
);
CREATE INDEX waybet_settings_member ON waybet_settings (member_id, game_id, id) WHERE deleted_at IS NULL;
CREATE INDEX waybet_settings_active ON waybet_settings (game_id, id) WHERE enabled AND deleted_at IS NULL;

CREATE TABLE waybet_periods (
    setting_id BIGINT NOT NULL REFERENCES waybet_settings(id),
    period_no TEXT NOT NULL,
    PRIMARY KEY (setting_id, period_no)
);

-- Internal association only: existing bet projections remain unchanged.
CREATE TABLE waybet_bets (
    bet_id BIGINT PRIMARY KEY REFERENCES bets(id),
    setting_id BIGINT NOT NULL,
    period_no TEXT NOT NULL,
    revision INTEGER NOT NULL,
    FOREIGN KEY (setting_id, period_no) REFERENCES waybet_periods(setting_id, period_no)
);
CREATE INDEX waybet_bets_setting ON waybet_bets (setting_id, revision, bet_id);

CREATE TABLE waybet_progress (
    setting_id BIGINT NOT NULL REFERENCES waybet_settings(id),
    bet_no INTEGER NOT NULL,
    step INTEGER NOT NULL CHECK (step >= 0),
    last_bet_id BIGINT NOT NULL REFERENCES waybet_bets(bet_id),
    PRIMARY KEY (setting_id, bet_no)
);

ALTER TABLE waybet_settings OWNER TO daxin;
ALTER TABLE waybet_periods OWNER TO daxin;
ALTER TABLE waybet_bets OWNER TO daxin;
ALTER TABLE waybet_progress OWNER TO daxin;

INSERT INTO schema_migrations (version, note)
VALUES ('0018_waybet.sql', 'member waybet settings and execution state');

COMMIT;
