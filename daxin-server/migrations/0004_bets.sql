-- M3 下注结算：注单主表。金额用 NUMERIC，派彩/退水/输赢快照全部留痕。
CREATE TABLE IF NOT EXISTS bets (
  id               BIGSERIAL PRIMARY KEY,
  member_id        BIGINT       NOT NULL REFERENCES accounts(member_id),
  game_id          INT          NOT NULL,
  period_no        VARCHAR(32)  NOT NULL,
  bet_no           INT          NOT NULL,
  market_type_id   INT          NOT NULL,
  bet_no_name      VARCHAR(128) NOT NULL DEFAULT '',
  odds             NUMERIC(12,4) NOT NULL,
  bet_money        NUMERIC(18,2) NOT NULL,
  unit_count       INT          NOT NULL DEFAULT 1,
  total_money      NUMERIC(18,2) NOT NULL,
  water_rate       NUMERIC(8,4) NOT NULL DEFAULT 0,
  bet_status       SMALLINT     NOT NULL DEFAULT 1,     -- 1有效
  settle_status    SMALLINT     NOT NULL DEFAULT 0,     -- 0未结算 1已结算 2注销退款
  result_status    VARCHAR(8)   NOT NULL DEFAULT '',
  result_money     NUMERIC(18,2) NOT NULL DEFAULT 0,    -- 派彩/退款金额（含本金）
  profit_money     NUMERIC(18,2) NOT NULL DEFAULT 0,    -- 会员输赢净额（不含退水）
  water_money      NUMERIC(18,2) NOT NULL DEFAULT 0,
  net_profit_money NUMERIC(18,2) NOT NULL DEFAULT 0,    -- profit + water
  settle_time      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_bets_member_created ON bets(member_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_bets_period ON bets(game_id, period_no);
CREATE INDEX IF NOT EXISTS idx_bets_unsettled ON bets(game_id, period_no) WHERE settle_status = 0;
CREATE INDEX IF NOT EXISTS idx_balance_logs_ref ON balance_logs(ref_id, change_type);
