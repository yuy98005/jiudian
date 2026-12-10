package bet

import (
	"errors"

	"github.com/shopspring/decimal"
)

// 报表聚合（W4）。列语义由真实黄金数据反推，见 docs/design/w4-report-notes.md。
// 每行 = 上级视角（ParentLevel）看其下级线（ChildLevel）；
// Parent* 列描述查看者自己，Child* 列描述被查看的下级（代理线或会员）。

const (
	ChildTypeLine   = 1 // 下级是代理线
	ChildTypeMember = 6 // 下级是会员（真实站类型码，非层级号）
)

// ReportBetInput 一注的报表输入：注单 + 该注的各级占成快照与分账结果。
type ReportBetInput struct {
	Stake        decimal.Decimal
	MemberResult decimal.Decimal // R：会员输赢净额（赢为正，不含退水）
	MemberWater  decimal.Decimal // 会员退水金额（= S × 会员退水率 / 100）
	Shares       []BetShare
	Results      []BetShareResult
}

// ReportRow 一行报表（列名对齐真实站接口字段）。
type ReportRow struct {
	ParentLevel int
	ChildLevel  int
	ChildType   int

	BetCount          int
	BetMoney          decimal.Decimal
	MemberBetMoney    decimal.Decimal
	MemberResultMoney decimal.Decimal
	MemberWaterMoney  decimal.Decimal
	MemberProfitMoney decimal.Decimal

	ChildHoldMoneyTurnOver     decimal.Decimal
	ChildProfitMoneyTurnOver   decimal.Decimal
	ChildHoldMoneyTurnOverRate decimal.Decimal // 由 FillTurnOverRates 跨兄弟行填充

	ParentHoldMoney           decimal.Decimal
	ParentHoldMoneyRate       decimal.Decimal
	ParentProfitMoney         decimal.Decimal
	ParentTotalProfitMoney    decimal.Decimal
	ParentHoldMoneyTurnOver   decimal.Decimal
	ParentProfitMoneyTurnOver decimal.Decimal
	ParentDiffWaterMoney      decimal.Decimal
	ParentOddsDiffMoney       decimal.Decimal
}

// AggregateReportRow 把一批注单汇总成一行报表。
// 符号规则：ChildProfitMoneyTurnOver 为正（下级缴上来），ParentProfitMoneyTurnOver 为负（本级缴上去）。
func AggregateReportRow(parentLevel, childLevel int, bets []ReportBetInput) (ReportRow, error) {
	if parentLevel == childLevel {
		return ReportRow{}, errors.New("parentLevel 与 childLevel 相同")
	}
	row := ReportRow{ParentLevel: parentLevel, ChildLevel: childLevel, ChildType: ChildTypeLine}
	if childLevel == LevelMember {
		row.ChildType = ChildTypeMember
	}
	for _, b := range bets {
		row.BetCount++
		row.BetMoney = row.BetMoney.Add(b.Stake)
		row.MemberBetMoney = row.MemberBetMoney.Add(b.Stake)
		row.MemberResultMoney = row.MemberResultMoney.Add(b.MemberResult)
		row.MemberWaterMoney = row.MemberWaterMoney.Add(b.MemberWater)

		ps, ok := findShare(b.Shares, parentLevel)
		if !ok {
			return ReportRow{}, errors.New("注单缺查看者层占成快照")
		}
		pr, ok := findResult(b.Results, parentLevel)
		if !ok {
			return ReportRow{}, errors.New("注单缺查看者层分账结果")
		}
		row.ParentHoldMoney = row.ParentHoldMoney.Add(ps.HoldRate.Div(hundredDec).Mul(b.Stake))
		row.ParentProfitMoney = row.ParentProfitMoney.Add(pr.Profit)
		row.ParentTotalProfitMoney = row.ParentTotalProfitMoney.Add(pr.TotalProfit)
		row.ParentHoldMoneyTurnOver = row.ParentHoldMoneyTurnOver.Add(pr.HoldTurnover)
		row.ParentProfitMoneyTurnOver = row.ParentProfitMoneyTurnOver.Sub(pr.ProfitTurnover)
		row.ParentDiffWaterMoney = row.ParentDiffWaterMoney.Add(pr.CommissionDiff)
		row.ParentOddsDiffMoney = row.ParentOddsDiffMoney.Add(pr.OddsDiff)

		if childLevel == LevelMember {
			// 会员作为下级：占成上缴基数 U=100%，盈亏上缴 = 会员盈亏（结果+退水）
			row.ChildHoldMoneyTurnOver = row.ChildHoldMoneyTurnOver.Add(b.Stake)
			row.ChildProfitMoneyTurnOver = row.ChildProfitMoneyTurnOver.Add(b.MemberResult.Add(b.MemberWater))
		} else {
			cr, ok := findResult(b.Results, childLevel)
			if !ok {
				return ReportRow{}, errors.New("注单缺下级层分账结果")
			}
			row.ChildHoldMoneyTurnOver = row.ChildHoldMoneyTurnOver.Add(cr.HoldTurnover)
			row.ChildProfitMoneyTurnOver = row.ChildProfitMoneyTurnOver.Add(cr.ProfitTurnover)
		}
	}
	row.MemberProfitMoney = row.MemberResultMoney.Add(row.MemberWaterMoney)
	if !row.BetMoney.IsZero() {
		row.ParentHoldMoneyRate = row.ParentHoldMoney.Div(row.BetMoney)
	}
	return row, nil
}

// FillTurnOverRates 按同一上级下的全部下级行，填充占成上缴占比（= 本行 / 合计）。
func FillTurnOverRates(rows []ReportRow) {
	total := decimal.Zero
	for _, r := range rows {
		total = total.Add(r.ChildHoldMoneyTurnOver)
	}
	if total.IsZero() {
		return
	}
	for i := range rows {
		rows[i].ChildHoldMoneyTurnOverRate = rows[i].ChildHoldMoneyTurnOver.Div(total)
	}
}

func findShare(shares []BetShare, level int) (BetShare, bool) {
	for _, s := range shares {
		if s.Level == level {
			return s, true
		}
	}
	return BetShare{}, false
}

func findResult(results []BetShareResult, level int) (BetShareResult, bool) {
	for _, r := range results {
		if r.Level == level {
			return r, true
		}
	}
	return BetShareResult{}, false
}
