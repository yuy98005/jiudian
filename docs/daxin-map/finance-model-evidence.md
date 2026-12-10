# 大信资金模型证据拆解（工匠版 · 持续打磨）

> **以 [`docs/business-model.md`](../business-model.md) 为准。** 本文是取证/推导过程记录，其中与总纲冲突的旧结论已作废。


> 这份文档是资金正确性的**唯一图纸**。每个字段三个状态：**实测验证**（真实数据精确吻合）/ **结构推断**（有证据但不充分）/ **未知**。
> 铁律：推断不得冒充实测；写代码前对应字段必须达到"实测验证"。
> 核心证据：`capture-evidence/admin-full-20261209/report-summary-sample.json`（zzk182 行，2026-12-09 真实管理端）

## 零、体系结构（已确认）

```
平台/TradingBackend?(大信) ── 公司(cat66666=用户) ── 一级代理 ── … ── 九级代理 ── 会员
```
- 九级代理体系真实计数：一120/二258/三408/四614/五573/六421/七239/八112/九40/会员12317
- 每条资金线沿代理链按**差额模型**分配：每层净赚 =（本层参数 − 下级参数）× 基数
- 平台只记账，资金线下结算；信用余额可为负（zzk199 = −4,551,317 真实证据）

## 一、已实测验证的关系（zzk182 行精确吻合）

| # | 关系 | 验证 |
|---|---|---|
| F1 | `MemberProfitMoney = MemberResultMoney + MemberWaterMoney` | 1937.9599+21559.0178=23496.9777 ✓精确 |
| F2 | `MemberWaterMoney/BetMoney ≈ 0.865%` | 21559.0178/2492372=0.8650% ✓（A盘退水率） |
| F3 | `ParentHoldMoney = BetMoney × ParentHoldMoneyRate` | 2492372×0.05=124618.6 ✓精确 |
| F4 | `ParentTotalProfitMoney = ParentProfitMoney + ParentOddsDiffMoney` | -1174.84683+(-23.62784)=-1198.47467 ✓精确 |
| F5 | `ParentProfitMoney ≈ −MemberProfitMoney × ParentHoldMoneyRate` | -23496.9777×0.05=-1174.84889 vs 实际-1174.84683，**差 0.00206** |
| F6 | `ChildHoldMoneyTurnOver = BetMoney × 下级占成率` | 2492372×0.1=249237.2 ✓精确 |
| F7 | `ChildProfitMoneyTurnOver ≈ MemberProfitMoney × 下级占成率` | 23496.9777×0.1=2349.69777 vs 实际2349.69352，**差 0.00425** |
| F8 | `ParentProfitMoney − ParentProfitMoneyTurnOver = ParentOddsDiffMoney`（数值上） | -1174.84683-(-1151.21899)=-23.62784 ✓精确 |
| F9 | 方向：`MemberProfitMoney` 正 = 会员赢钱（庄家亏）；Parent* 负 = 上级分摊亏损 | 当日会员净赢 2.3 万（返奖>100%），上级 -1174 亏 ✓方向一致 |

### F5/F7 的 0.002 级微差（重要线索，不是噪音）
实际值绝对值总比「占成率×会员净盈亏(含退水)」**略小**。假设：**占成只分摊 MemberResultMoney（净输赢），退水不走占成 chain，而是独立的退水差链**（ParentDiffWaterMoney 字段存在的意义）。待第二样本验证。

### ★ 占成链语义闭合（2026-12-10 突破）
用账户管理真实数据（公司 bh3577 95%、一级代理 zzk182 90%）与报表样本交叉验证：

- zzk182 = ChildLevel=2 = **一级代理**，Parent=公司(Level1)
- `ParentHoldMoneyRate=0.05` = **公司净占成率 = 95% − 90%** ✓
- ~~`ChildHoldMoneyTurnOver` = 一级代理净占成 10%，反推二级 80%~~ **（2026-12-10 作废：模板表头证实 ChildHoldMoneyTurnOver = "一级代理占成上缴" = 一级线上交给公司的 10% = 100% − 90%；一级自己留多少取决于二级的 TotalHoldRate。见 business-semantics-from-frontend.md）**
- 结论：**TotalHoldRate = 本级及下级占成总和（累计值），沿链递减；每层自己留 = 本层 TotalHoldRate − 直属下级 TotalHoldRate，上交 = 100% − 本层 TotalHoldRate**
- `ParentHoldMoney` = 上级从该线拿的占成金额 = BetMoney × (上级占成 − 本层占成)
- `ChildHoldMoneyTurnOver` = 本层净占成金额 = BetMoney × (本层占成 − 下级占成)
- 微差 0.002/0.004 = 逐注四舍五入累积，可接受

### ★ 三层实体（TradingBackend / Backend / Company）推断
- 报表字段分布：TradingBackend* 7 字段（Award/WaterMoney/TotalProfitMoney/PayRate/ProfitMoneyTurnOver/OddsDiffMoney）、Backend* 3 字段（HoldMoney/ProfitMoney/OddsDiffMoney）、Company 仅 CompanyId
- 证据：`IsTradingBackendFieldsVisible=false`（当前账号不可见该层字段）、`IsTradingBackendCompany=false`、公告"中间商设置密码保护功能"
- 推断：**TradingBackend=总盘口/总包（赔率源+PayRate 赔付率抽成）→ Backend=中间商（倒卖系统/占成）→ Company=公司（bh3577，95% 占成，= 用户）→ 一级代理…→会员**
- 用户自建平台后：用户 = 平台+公司一体，TradingBackend/Backend 两层消失，报表只需 Company 以下代理链。**待用户确认**

## 二、结构推断（有证据方向、未达到实测）

| 字段/机制 | 推断 | 依据 |
|---|---|---|
| 赔率差逐注公式 | 赔率=上游基准+Gap（Gap为负）；会员按低赔率派彩，层级按高赔率结算，差额归各级 | 赔率尾数统一 82 指纹；Gap 按盘口 A=-0.214/B=-0.300/C=-0.003 真实配置 |
| 退水差链 | `ParentDiffWaterMoney = Σ注额×(本层退水率−下级退水率)` | sim F2 测试数字自洽；真实报表该字段存在但样本空 |
| 占成链条方向 | 公司拿 (100%−一级占成)，一级拿 (一级−二级)，…，末级代理拿 (末级占成−0) | F2 sim 模型 + F5 实测方向吻合 |
| 补货 | 风险转嫁：把超敞口注单"飞"给上级/外部，SelfSell*/ParentSell* 结算 | 字段存在；IsAllowSell 全 false（公司/代理都不开） |
| 信用每日重置 | MoneyType=1 跨日 Balance→Credit | 用户定案；但与 zzk199 负 455 万的矛盾未解（Q2 待问） |

## 三、完全未知（不得写代码）

| 字段 | 问题 |
|---|---|
| `ChildHoldMoneyTurnOverRate=0.042058` | 不是 TurnOver/BetMoney(=0.1)，不是任何简单比。候选：占全平台货量比？一行样本死结 |
| `EarnOddsDiffMoney` vs `ChildOddsDiffMoney` vs `ParentOddsDiffMoney` | 三个赔率差字段的分配关系 |
| `ActualHoldRate*`（实际占成） | 与合同占成的差异（动态调整？） |
| `ParentCrossHold*`（跨期占成） | 跨期注单的占成处理 |
| `ChildExtraWaterMoney/ChildSalaryMoney/ChildCostMoney` | 额外退水/工资/成本——代理运营成本体系？ |
| `TradingBackendAward/WaterMoney/PayRate` | 平台层抽成机制——用户自建后是否消灭 |
| `SelfSellAward/SelfSellEarnWater/ParentSellRewardMoney` | 补货结算公式 |
| 连码部分命中派彩 | 子组合独立结算 or 按比例（QA-02） |

## 四、退水/限红/赔率差参数矩阵（2026-12-10 二次校验后修正）

### 4.1 重要纠正：TypeId 是"快捷模板"，不是游戏类型

真实提交 payload（`UpdateMemberLimitWater`，Status=1 成功）显示：**赛车 12 个 market × 9 盘口全部为同一套值**（A=0.865/B=3.005/C=3.865/D=0.895/E=2.895/F=3.895/G=0.985/H=2.985/I=3.985）。

`QuickLimitWaterSettings.TypeId 1/2/3/4` 是**快捷设置模板**（TypeId3 模板 A=8.6% 是高退水档模板），不是快乐彩退水率——此前"快乐彩退水高 10 倍"的推断**作废**。真实生效配置按 market×handicap 逐格存储；`SyncLimitWaterGameIds` 字段证实可一键同步到其他游戏。

### 4.2 各游戏退水真实证据状态

| 游戏 | 退水真实证据 | 状态 |
|---|---|---|
| 2001 赛车 | A=0.865 全套（3 份成功样本） | ✅ 实测 |
| 2102/2103 时时彩 | 无成功样本（Status=2 业务错误） | ❓ 未知 |
| 2202/2203 快乐彩 | 无成功样本 | ❓ 未知 |
| 2300/2301 快三 | 无成功样本 | ❓ 未知 |

公司级系统设置证据（`system-settings.json` 水位设置）给的是**公司默认矩阵** A=0.865/B=3.005/C=3.865/D=0.895/E=2.895/F=3.895（G-I "同结构"未给值）。

### 4.3 已入库参数（`finance_rate_rules` migration 0007）

四游戏类型 × A-I 通配基线 = 赛车实测矩阵外推（**外推，非各游戏实测**）：

| 盘口 | 退水 | Gap |
|---|---|---|
| A(1) | 0.865 | -0.214 |
| B(2) | 3.005 | -0.300 |
| C(3) | 3.865 | -0.003 |
| D(4) | 0.895 | -0.203 |
| E(5) | 2.895 | -0.303 |
| F(6) | 3.895 | -0.012 |
| G(7) | 0.985 | NULL |
| H(8) | 2.985 | NULL |
| I(9) | 3.985 | NULL |

- 限红：OneBetMin=2；赛车真实 per-market 值（21001=50000/300000，21002~21007=100000/1000000，21008~21012=5000/20000）
- `ReturnWaterRate` vs `ReturnWaterRateLimit`：当前值 vs 上级允许上限
- WaterStep=0.001（退水调整步进）；`ParentOneBetMax` = 上级限红上限

## 五、盘口商业语义（结构推断）

盘口 A-I = **客户分层定价九宫格**：代理开会员时指定盘口；不同盘口不同退水/赔率差/限红。ABC/DEF/GHI 呈低中高三档退水。推断 A 盘=普通（低退水），C/F/I=高返让利。会员下注快照 HandicapId 固化，赔率/退水/赔率差全部按该盘口的矩阵取值。

## 五之二、赔率差反推记录（2026-12-10 深挖）

### 赔率尾数指纹
171 行真实基准赔率（`shared/base_odds.json`）分析：
- MT2001 冠亚单码：42.4782 / 21.2782 / 14.1782 / 10.5782 / 8.4982 / 7.2882 / 6.2982 / 5.7882——**小数尾数统一 82**
- MT2002 两面：200201=2.1982（尾数82）、200202=1.7817（尾数17）
- MT2011（冠亚和值）：9.6561/9.5332/9.5832…（尾数无统一模式）
- 结论：单码/两面类赔率由**统一上游值减固定差分**生成（82 指纹）；和值类可能是独立定价

### 赔率差金额反推（一行样本的极限）
- `ParentOddsDiffMoney=-23.62784`，当日 `MemberResultMoney=1937.96`
- 比值 = 1.2192%（约 1.22%）
- 候选公式全部不吻合：`注额×|Gap|`（242,600）、`派彩×|Gap|/赔率`（188）、`|Gap|`（0.214）
- 1.22% 可能是多盘口 Gap 加权混合值——**单行样本无解，必须实验**
- 关联发现：`ParentProfitMoney − ParentProfitMoneyTurnOver = ParentOddsDiffMoney` 精确成立，三字段关系锁定为 `Profit = ProfitTurnOver + OddsDiff`；但 `TotalProfit = Profit + OddsDiff` 也成立（意味着 TotalProfit = TurnOver + 2×OddsDiff，两种口径对赔率差的包含关系不同，需要第二样本区分）

## 五之三、用户权威答案（2026-12-10，替代此前推断）

### A. 信用/现金与负余额（用户口述）
- **zzk199 的 −4,551,317 是现金模式**（MoneyType=2）余额，不是信用模式。
- 现金模式：额度用完即止、不重置，余额只做 +−，**可为负（亏穿=欠款，线下补）**。
- **代理有占成**：代理的占成盈亏同样进现金余额（钱包 + 占成收入 − 赔付支出）。
- 信用模式每日重置只针对 MoneyType=1（Balance→Credit），与现金模式无关。
- 待确认：线下结算周期（用户未答）。

### B. 赔率差公式（用户口述，权威）
> "上级给我 991，我调到 990，如果中了就能赚赔差 1。因为上级赔我 991，我赔下线 990，多出来的就是我的赔差。"

公式化：
- 每层有各自赔率（沿链递减：公司赔率 ≥ 一级 ≥ 二级 ≥ … ≥ 会员赔率，Gap ≤ 0）
- 会员中奖：**赔率差利润 = 中奖注额 × (上层赔率 − 本层赔率)**
- 只在**中奖注单**产生赔率差；输的注单无赔率差
- 用户例子：注额 1，上级赔率 9.91、本层 9.90 → 中奖时赚 0.01
- 这解释了报表 OddsDiff 金额小（23.63）：只有中奖注单才有，当日中奖注额远小于总注额
- 待验证：报表 ParentOddsDiffMoney 的符号方向与层级归属（谁记正谁记负）

### C. 补货与自动降赔（用户定案 2026-12-10 修订）
- 用户明确：**"这块后期再来"**——补货与自动降赔**暂不开发**，从当前范围移除，标记为后期阶段。
- 原因：公式复杂（大信全关闭无样本），用户判断当前优先级不在。
- 后续启动时需要的规则清单（已问过，用户未答）：
  补货：触发条件/补给对象/比例/结算方式
  降赔：触发条件/降幅阶梯/恢复时机

### D. 架构确认（用户 2026-12-10）
- 用户确认："对的，公司上面还有一个总盘口"——**自建平台后用户自己扮演总盘口 + 公司**，原 TradingBackend/Backend 两层消失。
- 三层字段分布理解（TradingBackend 7 字段/Backend 3 字段/Company 仅 ID）用户确认"对"。
- 报表范围：自建后只需 **公司 → 一级代理 → … → 会员** 这条链。

## 六、实验设计（用真实站当计算器，授权树内）

> 目标：把"结构推断"全部升级为"实测验证"。成本预算 < 20 元（200 元授权额度内）。
> 原则：已知全部输入参数 → 小额下注 → 结算后读报表 → 实际数字 vs 公式推算对账。

### 实验 E1：占成/退水差链验证（解决 F5/F7 微差）
1. zzkk688888 树下开二级测试代理（占成定 30%、退水全游戏统一 1.2%）
2. 其下开会员（退水 0.5%）→ 下注 2 元×若干（输赢各覆盖）
3. 结算后读三级报表：验证退水是否参与占成分摊

### 实验 E2：赔率差公式（解决最大未知）
1. 固定 A 盘会员下注已知赔率盘口 2 元
2. 中奖后对比：派彩、ParentOddsDiffMoney 与 注额×|Gap|、派彩×|Gap|/赔率 等候选公式
3. 需要不同赔率/不同注额至少 3 组区分候选

### 实验 E3：连码部分命中（QA-02）
快乐彩 2202 买一组连码含不同命中数子组合，看派彩

### 实验 E4：TurnOverRate 语义
同一代理两个下级不同注额，看 rate 是否随总量变化（验证"占比"假设）

### 前置询问用户（Q1/Q2/Q4/Q5/Q6/Q8/Q9/Q10 见会话记录）
