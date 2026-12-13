-- 0015: 迁移台账 + 读源/灰度策略表
-- 读源策略取代环境变量白名单：按账号、游戏或全局决定页面读取 Go 还是 sim。

CREATE TABLE IF NOT EXISTS schema_migrations (
  version    TEXT PRIMARY KEY,
  applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  note       TEXT NOT NULL DEFAULT ''
);

INSERT INTO schema_migrations (version, note) VALUES
  ('0001_init.sql', 'baseline before ledger'),
  ('0002_draws.sql', 'baseline before ledger'),
  ('0003_draw_source.sql', 'baseline before ledger'),
  ('0004_bets.sql', 'baseline before ledger'),
  ('0005_bet_serial.sql', 'baseline before ledger'),
  ('0006_credit_reset.sql', 'baseline before ledger'),
  ('0007_finance_rules.sql', 'baseline before ledger'),
  ('0008_odds_overrides.sql', 'baseline before ledger'),
  ('0009_game_controls.sql', 'baseline before ledger'),
  ('0010_bet_combinations.sql', 'baseline before ledger'),
  ('0011_account_alias.sql', 'baseline before ledger'),
  ('0012_w1_data_model.sql', 'baseline before ledger'),
  ('0013_money_precision.sql', 'baseline before ledger'),
  ('0014_market_controls.sql', 'baseline before ledger')
ON CONFLICT (version) DO NOTHING;

CREATE TABLE IF NOT EXISTS read_source_policies (
  id             BIGSERIAL PRIMARY KEY,
  name           TEXT NOT NULL UNIQUE,
  source         TEXT NOT NULL CHECK (source IN ('go', 'sim')),
  enabled        BOOLEAN NOT NULL DEFAULT TRUE,
  priority       INT NOT NULL DEFAULT 100,
  effective_from TIMESTAMPTZ NOT NULL DEFAULT now(),
  effective_to   TIMESTAMPTZ,
  reason         TEXT NOT NULL DEFAULT '',
  updated_by     TEXT NOT NULL DEFAULT '',
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS read_source_scopes (
  id          BIGSERIAL PRIMARY KEY,
  policy_id   BIGINT NOT NULL REFERENCES read_source_policies(id) ON DELETE CASCADE,
  scope_type  TEXT NOT NULL CHECK (scope_type IN ('all', 'game', 'account')),
  scope_value TEXT NOT NULL DEFAULT '',
  UNIQUE (policy_id, scope_type, scope_value)
);

CREATE INDEX IF NOT EXISTS idx_read_source_scopes_policy ON read_source_scopes(policy_id, scope_type);
CREATE INDEX IF NOT EXISTS idx_read_source_policies_active
  ON read_source_policies(enabled, priority DESC, effective_from);

CREATE TABLE IF NOT EXISTS read_source_changes (
  id         BIGSERIAL PRIMARY KEY,
  policy_id  BIGINT REFERENCES read_source_policies(id) ON DELETE SET NULL,
  action     TEXT NOT NULL,
  actor      TEXT NOT NULL DEFAULT '',
  detail     JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE schema_migrations OWNER TO daxin;
ALTER TABLE read_source_policies OWNER TO daxin;
ALTER TABLE read_source_scopes OWNER TO daxin;
ALTER TABLE read_source_changes OWNER TO daxin;

INSERT INTO read_source_policies (name, source, priority, reason, updated_by)
VALUES ('canary-nine-games', 'go', 200, '九款游戏 + 三个 QA 账号读 Go', 'migration-0015')
ON CONFLICT (name) DO NOTHING;

INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
SELECT p.id, 'game', g FROM read_source_policies p
CROSS JOIN unnest(ARRAY['2202','2203','2300','2301','2001','2002','2003','2102','2103']) AS g
WHERE p.name = 'canary-nine-games'
ON CONFLICT (policy_id, scope_type, scope_value) DO NOTHING;

INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
SELECT p.id, 'account', a FROM read_source_policies p
CROSS JOIN unnest(ARRAY['hyqa01','hyqa02','hyqa03']) AS a
WHERE p.name = 'canary-nine-games'
ON CONFLICT (policy_id, scope_type, scope_value) DO NOTHING;

INSERT INTO read_source_changes (policy_id, action, actor, detail)
SELECT id, 'create', 'migration-0015', '{"source":"go","games":9,"accounts":3}'::jsonb
FROM read_source_policies WHERE name = 'canary-nine-games'
ON CONFLICT DO NOTHING;
