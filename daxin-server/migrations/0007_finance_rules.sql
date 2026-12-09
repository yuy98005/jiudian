-- M3+ 资金参数矩阵与下注快照。退水率单位为百分数（0.865 = 0.865%）。
-- market_type_id=0 表示该游戏类型通配规则；market_type_id 精确值优先于通配。
CREATE TABLE IF NOT EXISTS finance_rate_rules (
  id             BIGSERIAL PRIMARY KEY,
  member_id      BIGINT NOT NULL DEFAULT 0,       -- 0=全局默认；否则账号级覆盖
  game_type      SMALLINT NOT NULL,               -- 1赛车/2时时彩/3快乐彩/4快三
  market_type_id INT NOT NULL DEFAULT 0,
  handicap_id    INT NOT NULL,                    -- 1-9 = A-I 盘
  water_rate     NUMERIC(8,4) NOT NULL,
  odds_gap       NUMERIC(10,5),                   -- 赔率差 Gap；证据未覆盖的盘口保留 NULL
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(member_id, game_type, market_type_id, handicap_id)
);
CREATE INDEX IF NOT EXISTS idx_finance_rules_lookup ON finance_rate_rules(member_id, game_type, market_type_id, handicap_id);

-- 真实 GetMemberQuickLimitWater 证据（2026-12-08）：A-I 盘退水矩阵。
-- 先作为高频彩通配基线；玩法级差异后续以真实取证逐格覆盖，不用推断冒充证据。
INSERT INTO finance_rate_rules (member_id, game_type, market_type_id, handicap_id, water_rate, odds_gap)
SELECT 0, gt, 0, h, wr, gap FROM (VALUES (1::smallint),(2::smallint),(3::smallint),(4::smallint)) gts(gt)
CROSS JOIN (VALUES
  (1, 0.865::numeric, -0.214::numeric),
  (2, 3.005::numeric, -0.300::numeric),
  (3, 3.865::numeric, -0.003::numeric),
  (4, 0.895::numeric, -0.203::numeric),
  (5, 2.895::numeric, -0.303::numeric),
  (6, 3.895::numeric, -0.012::numeric),
  (7, 0.985::numeric, NULL::numeric),
  (8, 2.985::numeric, NULL::numeric),
  (9, 3.985::numeric, NULL::numeric)
) AS matrix(h, wr, gap)
ON CONFLICT (member_id, game_type, market_type_id, handicap_id) DO NOTHING;

ALTER TABLE accounts ADD COLUMN IF NOT EXISTS handicap_id INT NOT NULL DEFAULT 1;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS handicap_id INT NOT NULL DEFAULT 1;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS finance_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb;
