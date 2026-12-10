# 业务语义：从真实前端模板读出的权威定义

> **以 [`docs/business-model.md`](../business-model.md) 为准。** 本文是取证/推导过程记录，其中与总纲冲突的旧结论已作废。


> 2026-12-10。前端模板是从真实站原样抓取的（字节级），**表头中文 ↔ 字段名**、表单标签、说明文字就是大信自己写的业务说明书。
> 以下每条都注明来源模板，优先级高于任何推断。

## 一、层级（报表模板 `Htmls/Report/list.html`）

| Level | 模板里的叫法 | 说明 |
|---|---|---|
| 0 | **总控**（"总控盈亏/总控实占成/总控跨盘占成"） | 公司之上的总盘口 = 用户确认"公司上面还有一个总盘口" |
| 1 | **公司** | bh3577 等 |
| 2–10 | 一级~九级代理 | |
| 11 | 会员 | |

- `TradingBackend*` 字段在模板里叫 **"控总"**（上缴比例%、控总公司赔率差、上缴控总盈亏），只有 `IsTradingBackendFieldsVisible=true` 才显示
- `Backend*` = **"后台"**（后台占成比例、后台货量占成盈亏、查看后台报表）
- 用户自建后：用户 = 总控 + 公司

## 二、报表字段 ↔ 中文表头（公司视角，ParentLevel=1 看一级代理）

| 字段 | 中文表头 | 备注 |
|---|---|---|
| BetCount / BetMoney | 注数 / 下注金额 | |
| MemberResultMoney | **会员奖金** | 实际是会员净输赢（不含本金、不含退水） |
| MemberWaterMoney | 会员退水 | |
| MemberProfitMoney | 会员盈亏 | = 奖金 + 退水（F1 实测） |
| ChildHoldMoneyTurnOver | **{下级}占成上缴** | 下级这条线**上交给我**的占成金额（不是"货量"） |
| ChildHoldMoneyTurnOverRate | {下级}上缴(%) | 仅 ParentLevel<2 显示；样本 4.2% 仍未解 |
| ChildProfitMoneyTurnOver | {下级}盈亏上缴 | |
| ParentHoldMoneyRate / ParentHoldMoney | {我}占成% / {我}占成 | 我自己留下的占成 |
| ParentDiffWaterMoney | **{我}佣金差** | 退水差 |
| SelfSellAward / SelfSellEarnWater | 补货奖金 / 补货退水 | 仅公司层 |
| ParentProfitMoney | {我}盈亏 | |
| EarnOddsDiffMoney | 赚取赔率差 | 仅公司层 |
| ParentOddsDiffMoney | {我}赔率差 | |
| ParentTotalProfitMoney | {我}总盈亏 | = 盈亏 + 赔率差（F4 实测） |
| ParentHoldMoneyTurnOver / ParentProfitMoneyTurnOver | {我}占成上缴 / {我}盈亏上缴 | 我再往上交的部分 |
| ParentProfitMoneyFix / ParentProfitMoneyRate | 固定比例盈亏 / 后台货量占成盈亏 | 仅总控视角 |
| ActualHoldRate* | 总控实占成% / 实占成 / 实盈亏 | 仅总控视角 |
| ParentCrossHold* | 跨盘占成% / 跨盘占成 / 跨盘货量占成盈亏 | reportType=10 跨盘占成报表 |

**"TurnOver" = 上缴，不是货量。** 之前把它理解成"货量"是错的。

报表类别（`Report/report.html`）：总账、分类账、大项分类账、我的占成、贡献度报表、总控总报表、月报表、跨盘占成报表、股份货量比；结算状态：已结算/未结算/全部。

## 三、占成（`Account/account_basic.html`）

- **`TotalHoldRate` = "本级及下级占成权限总和"**：这条线（我+我所有下级）合计最多吃多少成，**累计值，逐级递减**
- 账户列表在每个账号的上级列显示"上级账号 + 上级 HoldRate%"（如 zzk182 行：公司 bh3577 95%，本级 90%）
- 推导（与 zzk182 报表行精确吻合）：
  - 一级线 TotalHoldRate 90% → 上交给公司 10%（= ChildHoldMoneyTurnOver = BetMoney×10% ✓）
  - 公司线 95% → 公司自己留 95−90 = 5%（= ParentHoldMoney = BetMoney×5% ✓）
  - 剩下 5% 再上交总控（ParentHoldMoneyTurnOver）
  - **一级代理自己留多少，取决于它下面二级的 TotalHoldRate——之前写"二级=80%"是误读，作废**
- 占成修改**于每日 06:30 生效**（"将于隔日生效"）
- 总控对公司有两种占成方式：`HoldType=2` **固定占成比例**（FixateHoldRate）/ `HoldType=1` **后台占成比例**（BackendHoldRate）；另有**跨盘占成比例**（BackendCrossHoldRate）、**公司最低占成比例**（CompanyMinHoldRate）、**公司+中间商最低占成**
- **剩余占成（占余归）**：`IsCompanyHoldLeft`，下级没吃满的剩余成数归 **公司** 还是 **一级代理**
- **拦截占成**（`IsInterceptHold`）、**实际占成数**：
  "如果庄家先吃满，则不以所设成数来分配，以实际分配到拦货中金额为准"——需要在系统设置里配"拦货金额"才生效
- **补货是否占成**（`IsParentHoldSell`）

## 三之二、占成到底怎么设（代理端开户/修改表单 + 真实开户提交 payload）

开一个下级代理时，表单里设两类数：
1. **下级这条线的总占成** `TotalHoldRate`：按彩种组（BalanceGroup，高频彩=1）设，表示"下级本人 + 他所有下级"合计最多吃多少成。
2. **上级在这条线上的占成** `HoldSetting[].HoldRate`（表头"{上级}占成"）：**按每个游戏单独设**（2001…2301 九列），有"快速填写"`ParentHoldRateQuick` 一键套到全部游戏。
   - 约束（模板 max 属性）：修改时 上级占成 ≤ `MaxTotalHoldRate − TotalHoldRate`，即 上级占成 + 下级线总占成 ≤ 上级自己可分配的上限。
   - 没分完的剩余成数 → 按"**占余归**"（`IsCompanyHoldLeft`）归公司或一级代理。
3. **拦截占成**（`IsInterceptHold` / `InterceptHoldRate`）：**只有一级代理开二级代理时**出现（`MemberLevel==3` 且一级被允许拦截）。一级代理可以按每个游戏，从二级这条线的总占成里先"拦"下一部分（上限 = 二级线 TotalHoldRate），即二级线吃的成数里有一部分实际归一级。
- 真实证据：`agent2-create-20261208/maps/createmember-taps-parsed.json` 提交结构 `BalanceGroupSetting[{TotalHoldRate,ParentHoldRateQuick,Amount}] + HoldSetting[{GameId,HoldRate}]×9 + IsInterceptHoldQuick + IsParentHoldSell`；`GetMemberSetting(edit)` 回读 `HoldSetting[{GameId,HoldRate,InterceptHoldRate,IsInterceptHold}]`。
- 账户列表"占成"列 `list-holdsetting.html` 逐游戏显示：总控占成 / 公司占成 / 1–9 级占成——**同一条线在不同游戏上占成可以不同**。
- **实际占成**（`Account/ActualHoldRate.html`）：按彩种显示"占成比例%"的只读页，用于"庄家先吃满后按实际拦货分配"的结果展示；"拦货金额"输入只出现在七星类游戏，我们的 9 个游戏没有。

## 四、账户的其他开关（同一表单）

| 开关 | 含义 |
|---|---|
| 资金模式 | 信用模式 / 现金模式；现金模式有"是否可跨层级存取现金" |
| 额度设置 | 上级信用额度、本级信用额度、**剩余额度回收**、**最大亏损初始值、预加亏损值**、**盈利限制**（无限制/0.5 倍步进）、**次日信用额度**（须小于信用额度，次日 06:00 生效） |
| 允许赚取赔率差 | `IsAllowOddsGap`：这个账号能不能吃赔率差 |
| 是否允许调控赔率 / 自动降赔 | `IsAllowAdjustOdds` / `IsAllowAutoReduceOdds` |
| 补货 / 补货明细 | `IsAllowSell` / `IsAllowSellDetail` |
| 是否允许外调补货 | `IsAllowOuterSell`，06:30 生效 |
| 查看后台/总控报表汇总、明细 | 列表"总账"列 = `IsViewSummaryReport` |
| 水位设置模式 | 参考总控赔率 / 公司独立赔率 |
| 倍数投注 | `IsMultipleBet` |
| 退水模式（七星类） | 赔率差换水 / 直接退水 |

账户列表五盏灯（`Account/list.html`）：**跟投** `IsFollowBet`、**总账** `IsViewSummaryReport`、**补货** `IsAllowSell`、**占余归** `IsCompanyHoldLeft`（红灯=归一级代理）、**亏损** `IsMaxLostMoneyEnabled`。
账户状态优先级：停用 > 停押 > 锁定 > **亏损**（`IsMaxLostMoneyLimited`，亏到最大亏损线自动限制）> 启用。

## 五、补货（`Setting/sell.html`、`Monitor/sell.html`、`Stat/detail.html`）

- 补货设定：**手动 / 自动出货**
- 自动规则原文："每一个新单都会帮你进行超额计算……占成设置为 300，如果此时你的占成小于 300 系统则不会自动帮你补；必须占成大于 300 时，系统才会帮你补掉大于 300 的那部分"
  → **按投注项计算我的占成金额，超过阈值的部分自动补给上级/后台**
- 补货金额 < 0 时只能手动补
- 手动补货：即时注单里点某个号码的"盈亏"数字打开弹窗，字段：下注金额 / 盘口 / 退水% / 赔率
- 补仓明细：注单号、补货标识、补货时间、操作者、补货后台、补货会员、补货金额、盘口、赔率、退水、状态，可取消/恢复/修改
- （用户已定：补货、降赔后期再做）

## 六、即时注单 / 盈亏统计（代理每天盯的界面）

- 即时注单每个号码：**号码 / 赔率 / 注额 / 盈亏**。盈亏 = 这个号码开出时我的输赢（风险敞口）
- **实货 / 虚货 / 全部** 切换；按盘口 A–I 过滤；公司可选看某个一级代理
- 注单列表："注额低于 X 的注单不滚入本列表"，列：账号 / 注单 ID+时间 / 退水% / 明细 / 下注金额/{我}占成
- 快速调赔：开盘自动跌、开奖自动跌（以本期开奖结果判断）、按玩法全部调赔、正/反两面
- 盈亏统计（`Stat/stat.html`）：投注选项 / 注数 / 下注金额 / 占成 / 退水 / 彩金 / 平均赔率 / **预计盈亏** / 补仓 / 赔率

## 七、会员规则（`_pages/rules/game2202.html` 等）

- 派彩含本金；赔率以**确认投注时**为准
- 每注最高投注额按场次/投注项目/会员账号浮动，超额部分本公司有权取消
- 官方数据出错时，按官方最终数据**重新结算**
- 营业时间 09:00–04:00；快乐彩极速 75 秒一期，每天 912 期
- 快乐彩连码：任选二/选二连组/任选三/选三前组/任选四/任选五；**每个子组合独立判断**，号码全部相符才中奖

## 八、用户答复（2026-12-10）

1. **线下结账不归平台管**：结账由各方按报表自己结，平台不做结算周期；**报表必须实时**。
2. **总控给公司的分成方式：灵活**——固定占成比例 / 后台占成比例 / 跨盘占成三种都保留，按公司单独选。

已自查解决：
- **拦货金额 / 实际占成**：`account_returnwater.html` 里"拦货金额"列只在 `SevenStarLimitWaterSetting`（七星类游戏）表格出现，表单说明也写"七星相关游戏：对此会员的实际占成数"。**我们的 9 个高频彩不涉及**，不用做。
- **下级上缴(%)=4.2% 已查清**：前端 `format_value_general(-2)` 把值 ×100 显示为 "4.21%"。它不是占成率，而是**这个一级代理的占成上缴额，占公司全部下级占成上缴总额的比例**：249237.2 ÷ 0.0420582368676515 = **5926002.0999999962**，与一位小数的金额 5,926,002.1 相差仅 4×10⁻⁹（随机凑上的概率约千万分之一），即公司当天全部一级代理上缴合计 5,926,002.1。所以这一栏是"贡献占比"，只在公司/总控视角显示，用于看哪个一级代理上缴最多。实现：`本行 ChildHoldMoneyTurnOver ÷ Σ全部行 ChildHoldMoneyTurnOver`（合计/小计行不显示）。
