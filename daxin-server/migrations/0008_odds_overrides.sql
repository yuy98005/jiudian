-- DB 动态调赔 override：命中行优先于内嵌 GetBetData 基线；未命中仍用基线。
CREATE TABLE IF NOT EXISTS game_odds_overrides (
  game_id     INT NOT NULL,
  bet_no      INT NOT NULL,
  odds        NUMERIC(12,4) NOT NULL,
  is_paused   SMALLINT NOT NULL DEFAULT 0,
  updated_by  VARCHAR(64) NOT NULL DEFAULT '',
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (game_id, bet_no)
);
