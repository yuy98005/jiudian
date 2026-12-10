-- 金额精度对齐真实站（settlement-spec 2.4）：内部 4-6 位小数，黄金数据 member_result=1.8454 实测。
-- NUMERIC 扩精度无损。
ALTER TABLE accounts ALTER COLUMN balance TYPE NUMERIC(18,6);
ALTER TABLE accounts ALTER COLUMN credit TYPE NUMERIC(18,6);
ALTER TABLE balance_logs ALTER COLUMN amount TYPE NUMERIC(18,6);
ALTER TABLE balance_logs ALTER COLUMN balance_after TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN bet_money TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN total_money TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN result_money TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN profit_money TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN water_money TYPE NUMERIC(18,6);
ALTER TABLE bets ALTER COLUMN net_profit_money TYPE NUMERIC(18,6);
ALTER TABLE account_credit ALTER COLUMN amount TYPE NUMERIC(18,6);
ALTER TABLE account_credit ALTER COLUMN balance TYPE NUMERIC(18,6);
ALTER TABLE account_credit ALTER COLUMN next_day_amount TYPE NUMERIC(18,6);
ALTER TABLE account_bet_limit ALTER COLUMN one_bet_min TYPE NUMERIC(18,6);
ALTER TABLE account_bet_limit ALTER COLUMN one_bet_max TYPE NUMERIC(18,6);
ALTER TABLE account_bet_limit ALTER COLUMN one_item_max TYPE NUMERIC(18,6);
ALTER TABLE item_exposure ALTER COLUMN amount TYPE NUMERIC(18,6);
ALTER TABLE odds_matrix ALTER COLUMN one_bet_min TYPE NUMERIC(18,6);
ALTER TABLE odds_matrix ALTER COLUMN one_bet_max TYPE NUMERIC(18,6);
ALTER TABLE odds_matrix ALTER COLUMN one_item_max TYPE NUMERIC(18,6);

-- 公司总占成（总控给公司），实时滚单证据 90+5+5；用户兼两角，内部拆分。
ALTER TABLE site_settings ADD COLUMN IF NOT EXISTS company_total_hold NUMERIC(8,4) NOT NULL DEFAULT 95;
