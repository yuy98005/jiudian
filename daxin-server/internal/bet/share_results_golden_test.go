package bet

import (
	"encoding/json"
	"os"
	"strconv"
	"strings"
	"testing"

	"github.com/shopspring/decimal"
)

type goldenBet struct {
	BetID           int64   `json:"bet_id"`
	Odds            float64 `json:"odds"`
	Stake           float64 `json:"stake"`
	MemberWaterRate float64 `json:"member_water_rate"` // 小数（0.03 = 3%）
	Result          string  `json:"result"`
	MemberResult    float64 `json:"member_result"`
	MemberWater     float64 `json:"member_water"`
	Chain           []struct {
		Level     int    `json:"level"`
		Who       string `json:"who"`
		Hold      string `json:"hold"`       // "50%"
		LineWater string `json:"line_water"` // "3.865%"
		Odds      float64 `json:"odds"`
	} `json:"chain"`
	Views map[string]struct {
		Result float64 `json:"result"`
		Water  float64 `json:"water"`
	} `json:"views"`
}

type goldenFile struct {
	Bets []goldenBet `json:"bets"`
}

func pct(s string) decimal.Decimal {
	v, err := strconv.ParseFloat(strings.TrimSuffix(s, "%"), 64)
	if err != nil {
		panic(err)
	}
	return decimal.NewFromFloat(v)
}

// 用真实测试线黄金数据（docs/data/golden/test-line-20261210.json）逐注验证分账公式。
// 容差对齐 tools/check_spec_against_golden.py：1e-5，公司行 +5e-6。
func TestShareResultsGolden(t *testing.T) {
	raw, err := os.ReadFile("../../../docs/data/golden/test-line-20261210.json")
	if err != nil {
		t.Skipf("golden 文件不在（%v），跳过", err)
	}
	var g goldenFile
	if err := json.Unmarshal(raw, &g); err != nil {
		t.Fatalf("golden 解析失败: %v", err)
	}
	if len(g.Bets) == 0 {
		t.Fatal("golden 无数据")
	}
	checked := 0
	for _, b := range g.Bets {
		S := decimal.NewFromFloat(b.Stake)
		O := decimal.NewFromFloat(b.Odds)
		var R decimal.Decimal
		win := false
		switch b.Result {
		case "赢":
			R = S.Mul(O.Sub(decimal.NewFromInt(1)))
			win = true
		case "输":
			R = S.Neg()
		default:
			R = decimal.Zero
		}
		if diff := R.Sub(decimal.NewFromFloat(b.MemberResult)).Abs(); diff.GreaterThan(decimal.RequireFromString("0.00001")) {
			t.Errorf("bet %d 会员结果 R=%s golden=%v", b.BetID, R, b.MemberResult)
		}
		// 重建 shares：chain 给 L3/L2/L1（二级/一级/公司），补总控行
		hSum := decimal.Zero
		shares := make([]BetShare, 0, len(b.Chain)+1)
		type row struct{ lv int }
		for _, c := range b.Chain {
			hSum = hSum.Add(pct(c.Hold))
		}
		topH := decimal.NewFromInt(100).Sub(hSum)
		// U 自上而下累计：top U=0
		type kv struct {
			lv    int
			h, w  decimal.Decimal
			odds  decimal.Decimal
		}
		// golden chain 按深→浅排列（L3,L2,L1）；U 必须自上（浅）而下累计，需反序
		chainRows := []kv{{lv: 0, h: topH, w: pct(b.Chain[0].LineWater), odds: decimal.NewFromFloat(b.Chain[0].Odds)}}
		for i := len(b.Chain) - 1; i >= 0; i-- {
			c := b.Chain[i]
			chainRows = append(chainRows, kv{lv: c.Level, h: pct(c.Hold), w: pct(c.LineWater), odds: decimal.NewFromFloat(c.Odds)})
		}
		upper := decimal.Zero
		for _, cr := range chainRows {
			shares = append(shares, BetShare{
				Level: cr.lv, HoldRate: cr.h, UpperHoldSum: upper,
				WaterRate: cr.w, Odds: cr.odds,
			})
			upper = upper.Add(cr.h)
		}
		memberWater := decimal.NewFromFloat(b.MemberWaterRate).Mul(decimal.NewFromInt(100)) // 0.03 → 3
		results := ComputeShareResults(uint64(b.BetID), shares, S, R, memberWater, win)
		// 黄金命名：L3=二级(level3) L2=一级(level2) L1=公司(level1)
		names := map[int]string{3: "L3(二级)", 2: "L2(一级)", 1: "L1(公司)"}
		tol := decimal.RequireFromString("0.00001")
		for _, row := range results {
			name, ok := names[row.Level]
			if !ok {
				continue // 总控行 golden 未取样
			}
			gv, ok := b.Views[name]
			if !ok {
				t.Fatalf("bet %d 缺视角 %s", b.BetID, name)
			}
			lt := tol
			if row.Level == 1 {
				lt = decimal.RequireFromString("0.000015")
			}
			if diff := row.ResultMoney.Sub(decimal.NewFromFloat(gv.Result)).Abs(); diff.GreaterThan(lt) {
				t.Errorf("bet %d %s 结果 got %s want %v", b.BetID, name, row.ResultMoney, gv.Result)
			}
			if diff := row.WaterMoney.Sub(decimal.NewFromFloat(gv.Water)).Abs(); diff.GreaterThan(lt) {
				t.Errorf("bet %d %s 退水 got %s want %v", b.BetID, name, row.WaterMoney, gv.Water)
			}
			checked++
		}
		// 恒等式：Σ结果分担 = −R；Σ退水分担 = −会员退水
		sumR, sumW := decimal.Zero, decimal.Zero
		for _, row := range results {
			sumR = sumR.Add(row.ResultMoney)
			sumW = sumW.Add(row.WaterMoney)
		}
		if diff := sumR.Add(R).Abs(); diff.GreaterThan(tol) {
			t.Errorf("bet %d Σ结果分担 %s ≠ −R %s", b.BetID, sumR, R.Neg())
		}
		mw := S.Mul(memberWater).Div(decimal.NewFromInt(100))
		if diff := sumW.Add(mw).Abs(); diff.GreaterThan(tol) {
			t.Errorf("bet %d Σ退水分担 %s ≠ −会员退水 %s", b.BetID, sumW, mw.Neg())
		}
	}
	if checked == 0 {
		t.Fatal("未校验任何行")
	}
	t.Logf("golden 校验行数: %d", checked)
}
