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
- ⏳ 未做：SQL 聚合与 HTTP 接口、日期范围过滤、逐层下钻、45/30 天限制、兄弟行占比的真实多行样本。

## 四、报表层级结构
- 总账/分类账两类；每行 = 上级视角看下级线（ParentLevel/ChildLevel）；逐层下钻到逐注（bet_share_results 按 bet_id 可追溯）。
- 公司 45 天/中间层 30 天限制（site_settings 已建列）。
- 实现路径：bet_share_results 按 level+member_id+日期聚合 → 行；逐注下钻直接 join bets。
