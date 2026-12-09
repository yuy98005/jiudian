-- M2 期号开奖
CREATE TABLE IF NOT EXISTS draws (
  id          BIGSERIAL PRIMARY KEY,
  game_id     INT NOT NULL,
  period_no   VARCHAR(32) NOT NULL,
  draw_result VARCHAR(64) NOT NULL DEFAULT '',
  status      SMALLINT NOT NULL DEFAULT 0,  -- 0未开 1已开
  draw_time   TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(game_id, period_no)
);
CREATE INDEX IF NOT EXISTS idx_draws_game_period ON draws(game_id, period_no);
