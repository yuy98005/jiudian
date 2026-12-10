-- 迁移：账号登录别名 + 停用状态 + 迁移标记
-- 用户明确要求保留原始账号和登录别名；原 accounts 表缺 custom_account。
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS custom_account VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_paused BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_custom_account BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS migrated_from VARCHAR(32) NOT NULL DEFAULT '';

CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_custom_account
  ON accounts(custom_account) WHERE custom_account <> '';
