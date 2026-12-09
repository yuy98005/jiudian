-- 信用模式每日开门重置额度：记录每账户最近重置自然日。
-- NULL 表示后端首次接管该账户；首次只初始化日期，不清改既有余额（对齐 sim 保护语义）。
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS credit_reset_day DATE;
CREATE INDEX IF NOT EXISTS idx_accounts_credit_reset ON accounts(money_type, credit_reset_day) WHERE money_type = 1;
