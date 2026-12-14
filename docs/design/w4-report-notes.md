# W4 报表先导分析（2026-12-10，反推自黄金数据）

> 数据源：`docs/data/golden/test-line-20261210.json` report_rows（6 注测试线）、`company-report-20261210.json`（52 行）。
> 目的：W4 动手前，把报表列与 bet_share_results 的对应关系钉死。已验证的标 ✅，待验的标 ❓。

## 一、已反推的列语义（以"一级看二级线"行，U=上级占成之和、h=本级实占、S=下注额、R=会员结果、w=退水率）

| 报表列 | 含义 | 验证 |
|---|---|---|
| BetCount / BetMoney / MemberBetMoney | 注数 / 总下注 / 会员下注（下线视角含全部下线的） | ✅ 6/12/12 |
| MemberResultMoney | 会员输赢净额合计（不含退水） | ✅ −0.0478 |
| MemberWaterMoney | 会员退水合计 = ΣS×w_member | ✅ 0.36 |
| MemberProfitMoney | = Result + Water | ✅ 0.3122 |
| ChildHoldMoneyTurnOver | 下线占成上缴 = Σ S×U_child/100 | ✅ 12×0.5=6 |
| ChildProfitMoneyTurnOver | 下线盈亏上缴 = Σ U_child/100×(R+S×w_child/100) | ✅ 0.5×0.416=+0.208 |
| ParentHoldMoney | 本级占成金额 = Σ h_k/100×S | ✅ 0.4×12=4.8 |
| ParentHoldMoneyRate | h_k（占比形式） | ✅ 0.4 |
| ParentProfitMoney | 本级盈亏 = Σ（结果分担+退水分担）（= bet_share_results.profit 合计） | ✅ −0.1664 |
| ParentTotalProfitMoney | = ParentProfitMoney + ParentOddsDiffMoney | ✅（check_spec 52 行全验） |
| ParentHoldMoneyTurnOver | 本级占成上缴 = Σ S×U_k/100 | ✅ 12×0.1=1.2 |
| ChildHoldMoneyTurnOverRate | = ChildHoldMoneyTurnOver / 全部下级合计 | ✅（check_spec 52 行全验） |
| ParentDiffWaterMoney | 佣金差 = Σ commission_diff（备查列，不进盈亏） | ✅ 二级看会员 0.0519 |

## 二、盈亏上缴符号规则 ✅（2026-12-10 已钉死）
用测试线 6 注精确反推（S=12, R=−0.0478）：
- 核心公式同一：**盈亏上缴基数 = Σ U_k/100×(R + S×w_k/100)**（spec 2.2 原式，w_k 用各级自己的线退水）。
- **ChildProfitMoneyTurnOver = +基数**（下级缴上来的，视角为流入，正号）；测试线 +0.208 精确吻合。
- **ParentProfitMoneyTurnOver = −基数**（本级缴给上级的，视角为流出，负号）；测试线 −0.0416 精确吻合。
- company-report 52 行符号方向全部与此一致（A04 会员大输时 child 负/parent 正等）。
- 实现：bet_share_results.profit_turnover 存基数（正号规范），报表渲染时父列取负。

## 三、零值列（本期样本为 0，语义后期补）
Backend*/TradingBackend*/SelfSell*/ParentCross*/ActualHoldRate*/EarnOddsDiffMoney/OddsDiff*、ChildExtraWaterMoney/ChildSalaryMoney/ChildCostMoney——多为补货/跨盘/工资/费用相关，首版可置 0，随补货等后期功能补。

## 三点五、实现状态（2026-12-10）
- ✅ 聚合核心 `internal/bet/report_agg.go`：`AggregateReportRow`（Parent*/Child*/Member* 全部列）+ `FillTurnOverRates`（上缴占比）。
- ✅ 黄金测试 `report_agg_golden_test.go`：测试线两视角（一级看二级线 / 二级看会员）× 17 列 + ChildType（1=代理线，6=会员）全部一致。
- ✅ **SQL 聚合 + HTTP 接口**（`internal/report/`，2026-12-10 晚）：已注册 4 个真实路径
  - `GET /Report/GetReportSummary`：递归 CTE 按直属下级分组聚合；分页；小计/总计两行（总计行 TotalResult=0）；`parentid+childtype` 下钻
  - `GET /Report/GetReportMemberSummary`：会员按日期汇总（ChildType=5；2026-12-14 真实三期样本证实，`PeriodNo` 行内返回当期首期的推断口径）
  - `GET /Report/GetReportBetDetail`：逐注明细 + Parents（10→2 各级占成）+ YourResult*（查看者自身结果/退水；Profit 恒 0，真实站如此）
  - `GET /Report/GetReportLimitDays`：真实结构（`capture-evidence/agent-reports-visual-20261210`）——`{LimitDays, Games[], Last3Months["YYYY/MM"×3], IsTradingBackendFieldsVisible, IsEnabledOddsRecudeFieldsVisible, IsAllowHoldMoneyDiscountReport, IsTradingBackendCompany, EnabledProfitReportStatus}`
  - `GET /Report/GetCompanyGames`：Data 直接是游戏数组（真实抓包）
  - `GET /Report/GetPeriodData`：参数 `Data=JSON{startDate,endDate,gameId}`，返回 `{Periods:[期号...]}`（前端模板 tpl_period 两种结构都兼容，取 Periods 形态）
  - `GET /ProfitReport/GetInit`：与 GetReportLimitDays 同结构（真实抓包证实）
- ✅ 集成测试 `report_integration_test.go`：合成两级线 3 注，SQL 聚合与黄金验证过的纯函数逐列一致；兄弟行占比、小计/总计、childtype=1 整线汇总、权限拒绝、30 天上限、日期过滤、明细 Parents/YourResult 全过。
- ✅ 已部署（`/healthz` ok，4 个接口管理令牌冒烟通过）。
- ⏳ 未做：前端页面切到 Go（W7）；`/Report/GetLedgerSummary`（总账，真实站为权限门槛功能——代理访问返回 `Status:2 您无权查看此报表 CP1`，无响应样本）、折扣/补货/利润报表等其余接口。
- ✅ 2026-12-14 真实只读样本（`capture-evidence/agent-report-member-periods-20261214-051826`）：同一日 0685/0686/0687 三期全选时会员汇总只有 1 行 3 笔/6 元，`ReportDay=2026-12-9`；指定任一期号时会员汇总、注单明细和上级汇总均只保留该期。`periodNo` 必须参与 Summary/MemberSummary/BetDetail 过滤，日期参数需接受 `yyyy-M-d` 回传格式。
- ✅ 2026-12-14 真实未结算注单样本（`capture-evidence/real-unsettled-possible-20261214-140823`，授权树最小额 2 元，已记账并结算）：`SettleStatus=0` 的注单明细中 `MemberResultMoney=0`、`MemberProfitMoney=0`、`MemberWaterMoney=注额×会员退水率`、`MemberResultMoneyPossible=注额×(赔率−1)`；本页小计汇总 possible，最后的总计行 possible 恒为 0。查看者 `YourResultWaterMoney` 在未结算时也按占成/退水链投影，不能等 `bet_share_results` 结算后才显示。

## 三点六、实现口径（推断项，前端切换前需复核）
1. **下钻语义**：`childtype=1` → 整条线聚合成一行（"账号[会员]"，ChildType=2）；其余 → 逐个直属下级一行（代理线 ChildType=1 / 会员 ChildType=6）；同时有代理与直属会员时，会员另出一行汇总避免重复计算。
2. **小计/总计行**：小计 = 本页数据行之和（费率置 0），总计 = 小计但 TotalResult=0——与真实响应一致。
3. **权限**：会话令牌只能看自己及下级（沿 parent_id 上溯校验）；`X-Admin-Token` 为管理视角（默认公司虚拟账户，可 `viewer=<id>` 指定）。
4. **IsOddsDiff**：下级为代理线时 1，为会员时 0（与抓包一致）。

## 四、报表层级结构
- 总账/分类账两类；每行 = 上级视角看下级线（ParentLevel/ChildLevel）；逐层下钻到逐注（bet_share_results 按 bet_id 可追溯）。
- 公司 45 天/中间层 30 天限制（site_settings 已建列）。
- 实现路径：bet_share_results 按 level+member_id+日期聚合 → 行；逐注下钻直接 join bets。
