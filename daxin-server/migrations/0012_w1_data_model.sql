-- W1 数据模型（评审稿 docs/design/w1-data-model.md 落地）
-- 单位约定：率值一律百分数（50 = 50%，0.865 = 0.865%），与 0007 一致。
-- 金额 NUMERIC(18,6)（结算 4-6 位小数，见 settlement-spec 2.4）。

-- ============ 一、账户扩展 ============
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS memo VARCHAR(255) NOT NULL DEFAULT '';
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_loss_limited BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ;
-- 会员专用盘口（0007 已加 handicap_id）；各开关：
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_multiple_bet     BOOLEAN NOT NULL DEFAULT false; -- 倍数投注
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_sell          BOOLEAN NOT NULL DEFAULT false; -- 补货
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_sell_detail   BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_outer_sell    BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS view_summary_report BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS view_detail_report  BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS company_hold_left   BOOLEAN NOT NULL DEFAULT false; -- 占余归公司(true)/一级(false)
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_intercept_hold BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_adjust_odds   BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_auto_reduce_odds BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS allow_odds_gap      BOOLEAN NOT NULL DEFAULT false; -- 赚取赔率差
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_parent_hold_sell BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS over_level_save_draw BOOLEAN NOT NULL DEFAULT false;
-- 风控
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS max_lost_money     NUMERIC(18,2) NOT NULL DEFAULT 0;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS pre_add_lost_money NUMERIC(18,2) NOT NULL DEFAULT 0;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS profit_limit_rate  NUMERIC(8,4)  NOT NULL DEFAULT 0;
-- 安全
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS otp_secret VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS is_binding_otp BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS bind_ips VARCHAR(255) NOT NULL DEFAULT '';

-- ============ 二、额度（账户 × 彩种组） ============
-- balance_group：彩种组（真实站"高频彩"等分组）；当前证据只有 1 组，先 SMALLINT 默认 1 覆盖全部九游戏。
CREATE TABLE IF NOT EXISTS account_credit (
  member_id        BIGINT NOT NULL REFERENCES accounts(member_id),
  balance_group    SMALLINT NOT NULL DEFAULT 1,
  amount           NUMERIC(18,2) NOT NULL DEFAULT 0,   -- 信用额度/基本额度
  balance          NUMERIC(18,2) NOT NULL DEFAULT 0,   -- 余额（现金可负）
  next_day_amount  NUMERIC(18,2) NOT NULL DEFAULT 0,
  next_day_enabled BOOLEAN NOT NULL DEFAULT false,
  credit_reset_day DATE,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (member_id, balance_group)
);

-- ============ 三、占成 ============
-- 线总占成：本级及下级合计最多吃多少（按彩种组）
CREATE TABLE IF NOT EXISTS account_hold_line (
  member_id       BIGINT NOT NULL REFERENCES accounts(member_id),
  balance_group   SMALLINT NOT NULL DEFAULT 1,
  total_hold_rate NUMERIC(8,4) NOT NULL DEFAULT 0,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (member_id, balance_group)
);

-- 上级占成：上级在子线（child）上、逐游戏吃多少。生效时间制：取下注时刻最新生效行。
CREATE TABLE IF NOT EXISTS account_parent_hold (
  id                  BIGSERIAL PRIMARY KEY,
  child_member_id     BIGINT NOT NULL REFERENCES accounts(member_id),
  game_id             INT NOT NULL,
  parent_hold_rate    NUMERIC(8,4) NOT NULL DEFAULT 0,
  intercept_hold_rate NUMERIC(8,4) NOT NULL DEFAULT 0,
  is_intercept_hold   BOOLEAN NOT NULL DEFAULT false,
  effective_from      TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_parent_hold_lookup ON account_parent_hold(child_member_id, game_id, effective_from DESC);

-- ============ 四、赔率矩阵 / 退水 / 限额 ============
-- 设置玩法组 × 盘口逐格（总控层源头）。a_odds/限额在九盘间冗余存储，换单表直查。
CREATE TABLE IF NOT EXISTS odds_matrix (
  game_id           INT NOT NULL,
  setting_market_id INT NOT NULL,
  handicap_id       INT NOT NULL,             -- 1-9 = A-I
  group_name        VARCHAR(64) NOT NULL DEFAULT '',
  a_odds            NUMERIC(12,4) NOT NULL,
  gap               NUMERIC(10,5) NOT NULL DEFAULT 0,
  full_water        NUMERIC(8,4) NOT NULL DEFAULT 0,  -- 该盘满水退水（百分数）
  max_odds          NUMERIC(12,4) NOT NULL DEFAULT 0,
  backend_max_odds  NUMERIC(12,4) NOT NULL DEFAULT 0,
  one_bet_min       NUMERIC(18,2) NOT NULL DEFAULT 0,
  one_bet_max       NUMERIC(18,2) NOT NULL DEFAULT 0,
  one_item_max      NUMERIC(18,2) NOT NULL DEFAULT 0,
  updated_by        VARCHAR(64) NOT NULL DEFAULT '',
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (game_id, setting_market_id, handicap_id)
);
-- 盘口赔率 = a_odds + gap（settlement-spec 1.3，C 盘 121 项实测）

-- 下注玩法 → 设置玩法组映射（导入时按族展开到每个游戏）
CREATE TABLE IF NOT EXISTS bet_item_setting_map (
  game_id           INT NOT NULL,
  bet_no            INT NOT NULL,
  bet_market_id     INT NOT NULL,             -- 下注玩法（2011 冠军号码…）
  bet_market_name   VARCHAR(64) NOT NULL DEFAULT '',
  item_name         VARCHAR(64) NOT NULL DEFAULT '',
  setting_market_id INT NOT NULL,
  PRIMARY KEY (game_id, bet_no)
);

-- 人工/快速调赔增量（并入原 game_odds_overrides 语义；期号 NULL=长期）
CREATE TABLE IF NOT EXISTS odds_adjust (
  id          BIGSERIAL PRIMARY KEY,
  game_id     INT NOT NULL,
  bet_no      INT NOT NULL,
  period_no   VARCHAR(32),
  handicap_id INT NOT NULL DEFAULT 0,          -- 0=全部盘口（作用范围待查 Q1）
  delta       NUMERIC(10,5) NOT NULL,
  source      VARCHAR(16) NOT NULL DEFAULT 'manual', -- manual/fast/open_auto/draw_auto
  updated_by  VARCHAR(64) NOT NULL DEFAULT '',
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_odds_adjust_lookup ON odds_adjust(game_id, bet_no, period_no);

-- 账户退水：账户 × 游戏 × 设置玩法组 × 盘口（会员只有自身盘口那格有意义；约束 ≤ 父账户同格）
CREATE TABLE IF NOT EXISTS account_water (
  member_id         BIGINT NOT NULL REFERENCES accounts(member_id),
  game_id           INT NOT NULL,
  setting_market_id INT NOT NULL,
  handicap_id       INT NOT NULL,
  water_rate        NUMERIC(8,4) NOT NULL DEFAULT 0,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (member_id, game_id, setting_market_id, handicap_id)
);

-- 账户限额：账户 × 游戏 × 设置玩法组（约束 ≤ 父账户）
CREATE TABLE IF NOT EXISTS account_bet_limit (
  member_id         BIGINT NOT NULL REFERENCES accounts(member_id),
  game_id           INT NOT NULL,
  setting_market_id INT NOT NULL,
  one_bet_min       NUMERIC(18,2) NOT NULL DEFAULT 0,
  one_bet_max       NUMERIC(18,2) NOT NULL DEFAULT 0,
  one_item_max      NUMERIC(18,2) NOT NULL DEFAULT 0,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (member_id, game_id, setting_market_id)
);

-- 游戏设置（期号参数不再写死）
CREATE TABLE IF NOT EXISTS game_settings (
  game_id            INT PRIMARY KEY,
  name               VARCHAR(64) NOT NULL DEFAULT '',
  family             VARCHAR(16) NOT NULL DEFAULT '',  -- racing/ssc/keno/k3
  period_seconds     INT NOT NULL DEFAULT 300,
  open_phase         INT NOT NULL DEFAULT 0,
  close_seconds      INT NOT NULL DEFAULT 30,
  close_seconds_min  INT NOT NULL DEFAULT 15,
  close_seconds_max  INT NOT NULL DEFAULT 40,
  period_digits      INT NOT NULL DEFAULT 3,
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 站点设置（单条）
CREATE TABLE IF NOT EXISTS site_settings (
  id                 SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  company_report_days INT NOT NULL DEFAULT 45,
  middle_report_days  INT NOT NULL DEFAULT 30,
  lock_after_days     INT NOT NULL DEFAULT 15,
  use_safe_password   BOOLEAN NOT NULL DEFAULT true,
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO site_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

-- ============ 五、注单分层快照 ============
ALTER TABLE bets ADD COLUMN IF NOT EXISTS setting_market_id INT NOT NULL DEFAULT 0;
ALTER TABLE bets ADD COLUMN IF NOT EXISTS item_key VARCHAR(64) NOT NULL DEFAULT '';

-- 下注时固化：每注 × 每级（0 总控 / 1 公司 / 2-10 一级~九级代理）
CREATE TABLE IF NOT EXISTS bet_shares (
  bet_id         BIGINT NOT NULL REFERENCES bets(id),
  level          INT NOT NULL,
  member_id      BIGINT NOT NULL,              -- 该级账户（总控/公司可为虚账户 0/负数约定）
  hold_rate      NUMERIC(8,4) NOT NULL,        -- 该级实际占成（非累计）
  upper_hold_sum NUMERIC(8,4) NOT NULL,        -- U_k：k 以上各级 hold 之和
  water_rate     NUMERIC(8,4) NOT NULL,        -- w_k：上级给该级的线退水率
  odds           NUMERIC(12,4) NOT NULL,       -- 该级与上级结算赔率（赔率差用）
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (bet_id, level)
);
-- 约束（settlement-spec 1.5）：各级 hold_rate 之和 = 100

-- 结算时写入：报表全部由本表聚合
CREATE TABLE IF NOT EXISTS bet_share_results (
  bet_id          BIGINT NOT NULL REFERENCES bets(id),
  level           INT NOT NULL,
  result_money    NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 占成分担输赢 -h_k×R
  water_money     NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 占成分担退水
  commission_diff NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 佣金差
  odds_diff       NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 赔率差
  profit          NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 盈亏
  total_profit    NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 总盈亏
  hold_turnover   NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 占成上缴
  profit_turnover NUMERIC(18,6) NOT NULL DEFAULT 0,  -- 盈亏上缴
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (bet_id, level)
);

-- 单项累计（同期同项）：单项最高校验 + 即时注单视图
CREATE TABLE IF NOT EXISTS item_exposure (
  game_id    INT NOT NULL,
  period_no  VARCHAR(32) NOT NULL,
  bet_no     INT NOT NULL,
  member_id  BIGINT NOT NULL,                  -- 会员及各级上级各一行
  amount     NUMERIC(18,2) NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (game_id, period_no, bet_no, member_id)
);

-- ============ 六、运营管理 ============
CREATE TABLE IF NOT EXISTS operator_groups (
  id         BIGSERIAL PRIMARY KEY,
  name       VARCHAR(64) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS operator_group_privileges (
  group_id  BIGINT NOT NULL REFERENCES operator_groups(id),
  privilege VARCHAR(64) NOT NULL,              -- 32 项权限枚举
  PRIMARY KEY (group_id, privilege)
);
CREATE TABLE IF NOT EXISTS operators (
  id            BIGSERIAL PRIMARY KEY,
  account       VARCHAR(64) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL DEFAULT '',
  group_id      BIGINT NOT NULL DEFAULT 0,
  is_disabled   BOOLEAN NOT NULL DEFAULT false,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notices (
  id             BIGSERIAL PRIMARY KEY,
  content        TEXT NOT NULL DEFAULT '',
  show_order     INT NOT NULL DEFAULT 0,
  is_used        BOOLEAN NOT NULL DEFAULT true,
  visible_admin  BOOLEAN NOT NULL DEFAULT true,
  visible_lv1    BOOLEAN NOT NULL DEFAULT true,
  visible_lv2    BOOLEAN NOT NULL DEFAULT true,
  visible_lv3    BOOLEAN NOT NULL DEFAULT true,
  visible_lv4    BOOLEAN NOT NULL DEFAULT true,
  visible_lv5    BOOLEAN NOT NULL DEFAULT true,
  visible_lv6    BOOLEAN NOT NULL DEFAULT true,
  visible_lv7    BOOLEAN NOT NULL DEFAULT true,
  visible_lv8    BOOLEAN NOT NULL DEFAULT true,
  visible_lv9    BOOLEAN NOT NULL DEFAULT true,
  visible_member BOOLEAN NOT NULL DEFAULT true,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 一级代理设置：独立系统名称 + 6 位安全码
CREATE TABLE IF NOT EXISTS subcompany_settings (
  member_id      BIGINT PRIMARY KEY REFERENCES accounts(member_id),
  system_name    VARCHAR(64) NOT NULL DEFAULT '',
  safe_code_hash VARCHAR(255) NOT NULL DEFAULT '',
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 日志
CREATE TABLE IF NOT EXISTS system_setting_logs (   -- 操盘记录 11 类
  id           BIGSERIAL PRIMARY KEY,
  game_id      INT NOT NULL DEFAULT 0,
  period_no    VARCHAR(32) NOT NULL DEFAULT '',
  setting_type VARCHAR(32) NOT NULL,
  target_key   VARCHAR(64) NOT NULL DEFAULT '',
  old_value    TEXT NOT NULL DEFAULT '',
  new_value    TEXT NOT NULL DEFAULT '',
  operator     VARCHAR(64) NOT NULL DEFAULT '',
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_syslogs_game ON system_setting_logs(game_id, created_at DESC);
CREATE TABLE IF NOT EXISTS member_manage_logs (
  id BIGSERIAL PRIMARY KEY, member_id BIGINT NOT NULL DEFAULT 0,
  action VARCHAR(32) NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '',
  operator VARCHAR(64) NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS login_logs (
  id BIGSERIAL PRIMARY KEY, member_id BIGINT NOT NULL DEFAULT 0,
  account VARCHAR(64) NOT NULL DEFAULT '', ip VARCHAR(64) NOT NULL DEFAULT '',
  success BOOLEAN NOT NULL DEFAULT false, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS notice_logs (
  id BIGSERIAL PRIMARY KEY, notice_id BIGINT NOT NULL DEFAULT 0,
  action VARCHAR(16) NOT NULL DEFAULT '', operator VARCHAR(64) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS odds_change_logs (
  id BIGSERIAL PRIMARY KEY, game_id INT NOT NULL, bet_no INT NOT NULL DEFAULT 0,
  handicap_id INT NOT NULL DEFAULT 0, old_odds NUMERIC(12,4), new_odds NUMERIC(12,4),
  source VARCHAR(16) NOT NULL DEFAULT 'manual', operator VARCHAR(64) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 跟投（W10，先建表）
CREATE TABLE IF NOT EXISTS followbet_groups (
  id             BIGSERIAL PRIMARY KEY,
  name           VARCHAR(64) NOT NULL DEFAULT '',
  target_account VARCHAR(64) NOT NULL DEFAULT '',  -- 被跟账号
  game_id        INT NOT NULL DEFAULT 0,
  ratio          NUMERIC(8,4) NOT NULL DEFAULT 100, -- 跟投比例%
  direction      SMALLINT NOT NULL DEFAULT 1,       -- 1 正跟 2 反跟
  is_enabled     BOOLEAN NOT NULL DEFAULT true,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS followbet_executors (    -- 投注会员（外部站点账号，密码加密存）
  id            BIGSERIAL PRIMARY KEY,
  group_id      BIGINT NOT NULL REFERENCES followbet_groups(id),
  site_key      VARCHAR(64) NOT NULL DEFAULT '',   -- 外部站点标识
  nickname      VARCHAR(64) NOT NULL DEFAULT '',
  login_account VARCHAR(64) NOT NULL DEFAULT '',
  login_password_enc VARCHAR(255) NOT NULL DEFAULT '',
  safe_code_enc VARCHAR(255) NOT NULL DEFAULT '',
  ratio         NUMERIC(8,4) NOT NULL DEFAULT 100, -- 分配比例%
  is_enabled    BOOLEAN NOT NULL DEFAULT true,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS followbet_logs (
  id BIGSERIAL PRIMARY KEY, group_id BIGINT NOT NULL DEFAULT 0,
  executor_id BIGINT NOT NULL DEFAULT 0, src_bet_id BIGINT NOT NULL DEFAULT 0,
  out_bet_ref VARCHAR(64) NOT NULL DEFAULT '', status VARCHAR(16) NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============ 七、既有数据过渡 ============
-- accounts.credit/balance/total_hold_rate 暂保留（W2 切换读写后下线）；
-- 先把现有账户快照进新表，便于 W2/W3 开发期对照。
INSERT INTO account_credit (member_id, balance_group, amount, balance, credit_reset_day)
SELECT member_id, 1, credit, balance, credit_reset_day FROM accounts
ON CONFLICT (member_id, balance_group) DO NOTHING;
INSERT INTO account_hold_line (member_id, balance_group, total_hold_rate)
SELECT member_id, 1, total_hold_rate FROM accounts WHERE total_hold_rate > 0
ON CONFLICT (member_id, balance_group) DO NOTHING;
