# W1 数据模型评审稿（M1 第一步 · 2026-12-10）

> 依据：[`../business-model.md`](../business-model.md)、[`settlement-spec.md`](settlement-spec.md)、[`game-catalog.md`](game-catalog.md)。状态：**已实现（2026-12-10）**：迁移 0012/0013 已应用，九游戏设置已导入并校验 2782/2782，占成快照与分账结算已接线并过黄金测试。
> 目标：数据库能完整表达大信的账户、占成、盘口赔率退水、限额、注单分层快照；九游戏真实设置能原样导入、原样读出。

## 一、两套玩法编号（关键）

| 用途 | 编号 | 例 |
|---|---|---|
| **下注玩法**（GetBetData / DoBet / 注单） | BetNo + 下注 MarketTypeId | 2011 冠军号码、2012 冠军大小、2014 冠军龙虎、2001 冠亚和值、2002 冠亚和大小 |
| **设置玩法组**（水位、退水、限额、跳水） | 设置 MarketTypeId | 21001 冠亚,3~10单码、21002 1~10两面、21003 1~5龙虎、21004–21007 冠亚和大/小/单/双、21008–21012 冠亚和值分组 |

2001 真实对照（由 A 盘赔率完全匹配推出）：名次号码 → 21001；名次大小/单双 → 21002；名次龙虎 → 21003；冠亚和大小/单双 → 21004–21007；冠亚和值 3,4,18,19 / 5,6,16,17 / 7,8,14,15 / 9,10,12,13 / 11 → 21008–21012。
→ 需要表 `bet_item_setting_map`：游戏族 × BetNo → 设置玩法组。**四族 635 个投注项的映射已从真实数据生成**，见 `game-catalog.md` / `data/game-catalog.json`（导入即可）。

## 二、表设计

### 2.1 账户
**accounts**（扩展现有表）
- 身份：member_id、account（原始）、custom_account（登录别名）、nickname、memo、member_level(1–11)、parent_id
- 资金：money_type（1 信用 / 2 现金）
- 状态：is_disabled、is_paused、is_locked、is_loss_limited（自动）；last_login_at（N 天未登录锁定）
- 会员专用：handicap_id（A–I，会员单选）
- 开关：is_multiple_bet、allow_sell、allow_sell_detail、allow_outer_sell、view_summary_report、view_detail_report、company_hold_left（占余归：公司 / 一级）、allow_intercept_hold、allow_adjust_odds、allow_auto_reduce_odds、allow_odds_gap、is_parent_hold_sell、over_level_save_draw
- 风控：max_lost_money、pre_add_lost_money、profit_limit_rate
- 安全：password_hash、safe_code_hash、otp_secret / is_binding_otp、bind_ips

**account_credit**（账户 × 彩种组 balance_group）
- amount（信用额度 / 基本额度）、balance（余额，现金可负）、next_day_amount、next_day_enabled、credit_reset_day
- 约束：子级 amount 之和 ≤ 父级 amount（"可分配额度"）

### 2.2 占成
**account_hold_line**（账户 × 彩种组）
- total_hold_rate：本级及下级合计占成；上限 = 父级 total_hold_rate（MaxTotalHoldRate）

**account_parent_hold**（子账户 × 游戏）
- parent_hold_rate：上级在这条线上这个游戏吃多少
- intercept_hold_rate、is_intercept_hold：一级对二级的拦截占成
- 约束：parent_hold_rate + 子 total_hold_rate ≤ 父 total_hold_rate；剩余按父链上的 company_hold_left 归属
- **生效时间**：改动记 effective_from（"下期生效"/隔日 06:30），历史值保留，下注时按当时生效值取

### 2.3 盘口、赔率、退水、限额
**odds_matrix**（游戏 × 设置玩法组 × 盘口）——总控层源头
- a_odds（A 盘赔率，九盘相同字段）、gap（逐格存）、full_water（该盘满水退水）、max_odds（赔率上限，按玩法组）、backend_max_odds
- 盘口赔率 = a_odds + gap；初始值导入 `data/game-catalog.json`
- 同族游戏可"快速套用"：写入时复制到同族各游戏

**odds_adjust**（游戏 × BetNo × 期号可选）——人工/快速调赔产生的增量；保留调赔日志
- 待查：即时注单按盘口调赔时，增量是只作用于所选盘口，还是全部盘口一起

**account_water**（账户 × 游戏 × 设置玩法组 × 盘口）
- water_rate：该账户在该盘可拿的退水；约束 ≤ 父账户同格（会员只有自己盘口那一格有意义）

**account_bet_limit**（账户 × 游戏 × 设置玩法组）
- one_bet_min、one_bet_max、one_item_max；约束 ≤ 父账户

**game_settings**（游戏）
- close_seconds（+ min/max）、period_seconds、open_phase 等期号参数；不再写死在代码里

**site_settings**（单条）
- company_report_days(45)、middle_report_days(30)、lock_after_days(15)、use_safe_password

### 2.4 注单与分层快照
**bets**（扩展现有表）
- 新增：handicap_id、setting_market_id、odds（成交）、member_water_rate、item_key（同期同项累计用）

**bet_shares**（注单 × 层级 2–10 + 公司 1 + 总控 0）——下注时固化
- member_id、level、hold_rate（该级实际占成，非累计）、upper_hold_sum（U_k）、water_rate（上级给该级的线退水 w_k）、odds（该级与上级结算的赔率，用于赔率差）；计算规则见 `settlement-spec.md` 1.4–1.5
- 约束：各级 hold_rate 之和 = 100（含公司、总控）

**bet_share_results**（注单 × 层级）——结算时写入
- result_money（占成分担的输赢）、water_money（占成分担的退水）、commission_diff（佣金差）、odds_diff（赔率差）、profit、total_profit、hold_turnover（占成上缴）、profit_turnover（盈亏上缴）
- 报表全部由这张表聚合，保证实时、可逐注追溯

**item_exposure**（游戏 × 期号 × BetNo × 账户层级）——单项最高校验与即时注单"注额/盈亏"视图

### 2.5 运营管理
- operators、operator_groups、operator_group_privileges（32 项权限枚举）
- notices（content、show_order、is_used、visible_admin、visible_lv1..lv9、visible_member）
- subcompany_settings（一级代理：system_name、safe_code_hash）
- logs：system_setting_logs（操盘记录 11 类，前值/后值/操作者/期号）、member_manage_logs、login_logs、notice_logs、odds_change_logs
- followbet_groups（组名、目标账号、比例、游戏、正跟/反跟、状态）、followbet_executors（外部站点网名、账号、加密保存的密码与安全码、分配比例）、followbet_logs

## 三、和现有 Go 表的关系
| 现有 | 处理 |
|---|---|
| accounts | 扩展字段；total_hold_rate 迁到 account_hold_line |
| finance_rate_rules | 由 odds_matrix + account_water 取代（修正快三、快乐彩连码退水） |
| game_odds_overrides | 并入 odds_adjust |
| bets.finance_snapshot | 拆成 bet_shares 正规表 |
| game_controls、draws、balance_logs | 保留 |

## 四、验收（W1 完成标准）
1. 验收细则见 [`acceptance.md`](acceptance.md) W1 节；九游戏真实设置（水位 108/81/171/252 格、限额、封盘秒）导入后，按大信接口格式读出与原始抓包逐字段一致
2. 实时滚单 30 注的账户线（各级占成）用 account_hold_line + account_parent_hold 能还原出相同的各级 hold_rate
3. 测试线（一级 → agent2 线 50 / 一级各游戏 20 → 会员 agent2 各游戏 50、C 盘、退水 3.0）能完整表达

## 五、仍待查（不阻塞建表，影响 W2/W3 逻辑）
1. 调赔增量对盘口的作用范围；以及 `settlement-spec.md` 第三节 Q1–Q7
2. ~~佣金差逐级分配~~ → 已验证，见总纲第六节（bet_shares 需存每级 hold_rate、U_k、w_k）
3. ~~占余归~~ → 测试线实测剩余 20% 归一级（一级实占 40%）；归公司的情况待另取样
4. 拦截占成与 parent_hold 同时存在时的先后
