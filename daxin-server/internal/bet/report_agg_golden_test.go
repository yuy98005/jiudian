package bet

import (
	"encoding/json"
	"os"
	"testing"

	"github.com/shopspring/decimal"
)

type goldenReportRow struct {
	ParentLevel                int     `json:"ParentLevel"`
	ChildLevel                 int     `json:"ChildLevel"`
	ChildType                  int     `json:"ChildType"`
	BetCount                   int     `json:"BetCount"`
	BetMoney                   float64 `json:"BetMoney"`
	MemberBetMoney             float64 `json:"MemberBetMoney"`
	MemberResultMoney          float64 `json:"MemberResultMoney"`
	MemberWaterMoney           float64 `json:"MemberWaterMoney"`
	MemberProfitMoney          float64 `json:"MemberProfitMoney"`
	ChildHoldMoneyTurnOver     float64 `json:"ChildHoldMoneyTurnOver"`
	ChildProfitMoneyTurnOver   float64 `json:"ChildProfitMoneyTurnOver"`
	ChildHoldMoneyTurnOverRate float64 `json:"ChildHoldMoneyTurnOverRate"`
	ParentHoldMoney            float64 `json:"ParentHoldMoney"`
	ParentHoldMoneyRate        float64 `json:"ParentHoldMoneyRate"`
	ParentProfitMoney          float64 `json:"ParentProfitMoney"`
	ParentTotalProfitMoney     float64 `json:"ParentTotalProfitMoney"`
	ParentHoldMoneyTurnOver    float64 `json:"ParentHoldMoneyTurnOver"`
	ParentProfitMoneyTurnOver  float64 `json:"ParentProfitMoneyTurnOver"`
	ParentDiffWaterMoney       float64 `json:"ParentDiffWaterMoney"`
	ParentOddsDiffMoney        float64 `json:"ParentOddsDiffMoney"`
}

// 用真实测试线黄金数据验证报表聚合（W4）：6 注 → 两个视角的行，逐列对齐。
func TestReportAggGolden(t *testing.T) {
	raw, err := os.ReadFile("../../../docs/data/golden/test-line-20261210.json")
	if err != nil {
		t.Skipf("golden 文件不在（%v），跳过", err)
	}
	var g struct {
		Bets       []goldenBet                `json:"bets"`
		ReportRows map[string]goldenReportRow `json:"report_rows"`
	}
	if err := json.Unmarshal(raw, &g); err != nil {
		t.Fatalf("golden 解析失败: %v", err)
	}
	if len(g.Bets) == 0 || len(g.ReportRows) == 0 {
		t.Fatal("golden 缺数据")
	}

	inputs := make([]ReportBetInput, 0, len(g.Bets))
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
		}
		shares := goldenShares(b)
		memberWaterRate := decimal.NewFromFloat(b.MemberWaterRate).Mul(decimal.NewFromInt(100))
		results := ComputeShareResults(uint64(b.BetID), shares, S, R, memberWaterRate, win)
		inputs = append(inputs, ReportBetInput{
			Stake:        S,
			MemberResult: R,
			MemberWater:  S.Mul(memberWaterRate).Div(hundredDec),
			Shares:       shares,
			Results:      results,
		})
	}

	// 视角：一级(2)看二级线(3)；二级(3)看会员(11)
	cases := map[string][2]int{
		"一级看二级线": {2, 3},
		"二级看会员":  {3, LevelMember},
	}
	tol := decimal.RequireFromString("0.00001")
	for name, pc := range cases {
		want, ok := g.ReportRows[name]
		if !ok {
			t.Fatalf("golden 缺视角 %s", name)
		}
		got, err := AggregateReportRow(pc[0], pc[1], inputs)
		if err != nil {
			t.Fatalf("%s 聚合失败: %v", name, err)
		}
		rows := []ReportRow{got}
		FillTurnOverRates(rows)
		got = rows[0]
		checks := []struct {
			col  string
			got  decimal.Decimal
			want float64
		}{
			{"BetCount", decimal.NewFromInt(int64(got.BetCount)), float64(want.BetCount)},
			{"BetMoney", got.BetMoney, want.BetMoney},
			{"MemberBetMoney", got.MemberBetMoney, want.MemberBetMoney},
			{"MemberResultMoney", got.MemberResultMoney, want.MemberResultMoney},
			{"MemberWaterMoney", got.MemberWaterMoney, want.MemberWaterMoney},
			{"MemberProfitMoney", got.MemberProfitMoney, want.MemberProfitMoney},
			{"ChildHoldMoneyTurnOver", got.ChildHoldMoneyTurnOver, want.ChildHoldMoneyTurnOver},
			{"ChildProfitMoneyTurnOver", got.ChildProfitMoneyTurnOver, want.ChildProfitMoneyTurnOver},
			{"ChildHoldMoneyTurnOverRate", got.ChildHoldMoneyTurnOverRate, want.ChildHoldMoneyTurnOverRate},
			{"ParentHoldMoney", got.ParentHoldMoney, want.ParentHoldMoney},
			{"ParentHoldMoneyRate", got.ParentHoldMoneyRate, want.ParentHoldMoneyRate},
			{"ParentProfitMoney", got.ParentProfitMoney, want.ParentProfitMoney},
			{"ParentTotalProfitMoney", got.ParentTotalProfitMoney, want.ParentTotalProfitMoney},
			{"ParentHoldMoneyTurnOver", got.ParentHoldMoneyTurnOver, want.ParentHoldMoneyTurnOver},
			{"ParentProfitMoneyTurnOver", got.ParentProfitMoneyTurnOver, want.ParentProfitMoneyTurnOver},
			{"ParentDiffWaterMoney", got.ParentDiffWaterMoney, want.ParentDiffWaterMoney},
			{"ParentOddsDiffMoney", got.ParentOddsDiffMoney, want.ParentOddsDiffMoney},
		}
		for _, c := range checks {
			if d := c.got.Sub(decimal.NewFromFloat(c.want)).Abs(); d.GreaterThan(tol) {
				t.Errorf("%s %s got %s want %v", name, c.col, c.got, c.want)
			}
		}
		if got.ChildType != want.ChildType {
			t.Errorf("%s ChildType got %d want %d", name, got.ChildType, want.ChildType)
		}
	}
}
