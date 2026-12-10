package bet

import (
	"github.com/shopspring/decimal"
)

// 分层结算（settlement-spec 2.2，测试线 6 注 × 3 视角实测验证）。
// 率值百分数；金额结果保留 6 位小数（spec 2.4）。

var hundredDec = decimal.NewFromInt(100)

// ComputeShareResults 计算一注的各级分账。
// shares 必须含完整链（总控/公司/代理，ComputeShares 输出，顺序无关）；
// memberResult R：会员输赢净额（赢为正，不含退水）；memberWaterRate：会员实际退水（百分数）。
func ComputeShareResults(betID uint64, shares []BetShare, stake, memberResult, memberWaterRate decimal.Decimal, memberWin bool) []BetShareResult {
	byLevel := make(map[int]BetShare, len(shares))
	levels := make([]int, 0, len(shares))
	for _, s := range shares {
		byLevel[s.Level] = s
		levels = append(levels, s.Level)
	}
	// 排序：总控(0) 在最上，逐级向下
	for i := 0; i < len(levels); i++ {
		for j := i + 1; j < len(levels); j++ {
			if levels[j] < levels[i] {
				levels[i], levels[j] = levels[j], levels[i]
			}
		}
	}
	ten4 := decimal.NewFromInt(10000)
	rows := make([]BetShareResult, 0, len(levels))
	for idx, lv := range levels {
		k := byLevel[lv]
		// 下级边：更深一级；最深代理的下级是会员（w=会员退水, U=100）
		var childWater, childU, childOdds decimal.Decimal
		if idx == len(levels)-1 {
			childWater = memberWaterRate
			childU = hundredDec
			childOdds = k.Odds // 会员与代理同赔率时赔率差为 0（Q2 待取证）
		} else {
			c := byLevel[levels[idx+1]]
			childWater = c.WaterRate
			childU = c.UpperHoldSum
			childOdds = c.Odds
		}
		// result_k = −h_k × R（h 百分数）
		result := k.HoldRate.Div(hundredDec).Mul(memberResult).Neg()
		// water_k = S × (w_k U_k − w_c U_c) / 10000
		water := stake.Mul(k.WaterRate.Mul(k.UpperHoldSum).Sub(childWater.Mul(childU))).Div(ten4)
		// commission_k = S × (w_k − w_c) × U_k / 10000（赚水备查列，不进盈亏——已含在 water 净额里）
		commission := stake.Mul(k.WaterRate.Sub(childWater)).Mul(k.UpperHoldSum).Div(ten4)
		// odds_diff（Q2 待取证，按 spec 推断式）：仅赢注 S × (odds_k − odds_c) × U_k / 100
		oddsDiff := decimal.Zero
		if memberWin {
			oddsDiff = stake.Mul(k.Odds.Sub(childOdds)).Mul(k.UpperHoldSum).Div(hundredDec)
		}
		profit := result.Add(water)
		rows = append(rows, BetShareResult{
			BetID:          betID,
			Level:          lv,
			ResultMoney:    result,
			WaterMoney:     water,
			CommissionDiff: commission,
			OddsDiff:       oddsDiff,
			Profit:         profit,
			TotalProfit:    profit.Add(oddsDiff),
			// hold_turnover = S × U_k / 100
			HoldTurnover: stake.Mul(k.UpperHoldSum).Div(hundredDec),
			// profit_turnover = U_k/100 × (R + S × w_k/100)
			ProfitTurnover: k.UpperHoldSum.Div(hundredDec).Mul(memberResult.Add(stake.Mul(k.WaterRate).Div(hundredDec))),
		})
	}
	return rows
}
