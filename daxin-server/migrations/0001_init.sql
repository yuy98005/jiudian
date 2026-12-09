-- M1 账号认证 · 初始 schema（统一账户树：代理+会员同表，member_id/parent_id 构成层级）
CREATE TABLE IF NOT EXISTS accounts (
  member_id      BIGSERIAL PRIMARY KEY,
  account        VARCHAR(64) UNIQUE NOT NULL,
  password_hash  VARCHAR(255) NOT NULL DEFAULT '',
  safe_code_hash VARCHAR(255) NOT NULL DEFAULT '',
  nickname       VARCHAR(64)  NOT NULL DEFAULT '',
  parent_id      BIGINT       NOT NULL DEFAULT 0,
  parent_level   INT          NOT NULL DEFAULT 0,
  member_level   INT          NOT NULL DEFAULT 0,
  money_type     SMALLINT     NOT NULL DEFAULT 1,      -- 1=信用 2=现金
  balance        NUMERIC(18,2) NOT NULL DEFAULT 0,
  credit         NUMERIC(18,2) NOT NULL DEFAULT 100000,
  total_hold_rate NUMERIC(8,4) NOT NULL DEFAULT 0,
  is_disabled    BOOLEAN      NOT NULL DEFAULT false,
  is_locked      BOOLEAN      NOT NULL DEFAULT false,
  created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_accounts_parent ON accounts(parent_id);

-- 资金流水（对账核心）
CREATE TABLE IF NOT EXISTS balance_logs (
  id          BIGSERIAL PRIMARY KEY,
  member_id   BIGINT       NOT NULL,
  change_type VARCHAR(32)  NOT NULL,   -- bet/payout/water/adjust/credit_reset/migrate_init
  amount      NUMERIC(18,2) NOT NULL,
  balance_after NUMERIC(18,2) NOT NULL,
  ref_id      VARCHAR(64)  NOT NULL DEFAULT '',  -- 关联注单/期号
  remark      VARCHAR(255) NOT NULL DEFAULT '',
  created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_balance_logs_member ON balance_logs(member_id, created_at);
