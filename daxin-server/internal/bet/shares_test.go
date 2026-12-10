package bet

import (
	"testing"

	"github.com/shopspring/decimal"
)

func dec(s string) decimal.Decimal { return decimal.RequireFromString(s) }

// 测试线黄金配置（capture-evidence + docs/data/golden/test-line-20261210.json）：
// 一级(zzkk688888) 线 90，给 agent2 线 50、9 游戏各吃 20；agent2 给会员各游戏吃 50；
// 会员 C 盘退水 3.0（满水 3.865，线退水按满水）。实测结果：agent2 h=50，一级 h=40，公司 5，总控 5。
func testLineChain() []ShareNode {
	return []ShareNode{
		{MemberID: 4330789, Level: LevelMember, WaterRate: dec("3.0"), Odds: dec("9.6135")},
		{MemberID: 4330039, Level: 3, LineTotal: dec("50"), HoldOnChild: dec("50"), WaterRate: dec("3.865"), Odds: dec("9.6135")},
		{MemberID: 4200001, Level: LevelLv1, LineTotal: dec("90"), HoldOnChild: dec("20"), WaterRate: dec("3.865"), Odds: dec("9.6135")},
	}
}

func TestComputeSharesTestLine(t *testing.T) {
	rows, err := ComputeShares(testLineChain(), false, dec("95"))
	if err != nil {
		t.Fatalf("ComputeShares err: %v", err)
	}
	want := map[int]struct{ h, u string }{
		LevelTop:     {"5", "0"},
		LevelCompany: {"5", "5"},
		LevelLv1:     {"40", "10"}, // 20 上级占成 + 20 占余归
		3:            {"50", "50"}, // agent2
	}
	if len(rows) != len(want) {
		t.Fatalf("rows len = %d, want %d", len(rows), len(want))
	}
	for _, r := range rows {
		w, ok := want[r.Level]
		if !ok {
			t.Fatalf("unexpected level %d", r.Level)
		}
		if !r.HoldRate.Equal(dec(w.h)) {
			t.Errorf("level %d hold = %s, want %s", r.Level, r.HoldRate, w.h)
		}
		if !r.UpperHoldSum.Equal(dec(w.u)) {
			t.Errorf("level %d U = %s, want %s", r.Level, r.UpperHoldSum, w.u)
		}
	}
}

// 恒等式：任意有效配置各级合计 = 100
func TestComputeSharesInvariant(t *testing.T) {
	cases := [][]ShareNode{
		// 深链：中间层 P=0（实时滚单黄金样本里有 0 占成的中间层）
		{
			{MemberID: 1, Level: LevelMember, WaterRate: dec("0"), Odds: dec("9.6015")},
			{MemberID: 2, Level: 7, LineTotal: dec("10"), HoldOnChild: dec("0"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
			{MemberID: 3, Level: 6, LineTotal: dec("20"), HoldOnChild: dec("0"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
			{MemberID: 4, Level: 5, LineTotal: dec("40"), HoldOnChild: dec("20"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
			{MemberID: 5, Level: 4, LineTotal: dec("60"), HoldOnChild: dec("20"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
			{MemberID: 6, Level: 3, LineTotal: dec("80"), HoldOnChild: dec("10"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
			{MemberID: 7, Level: LevelLv1, LineTotal: dec("90"), HoldOnChild: dec("40"), WaterRate: dec("0.865"), Odds: dec("9.6015")},
		},
		// 两级线
		{
			{MemberID: 1, Level: LevelMember, WaterRate: dec("3.865"), Odds: dec("1.9227")},
			{MemberID: 2, Level: 3, LineTotal: dec("85"), HoldOnChild: dec("85"), WaterRate: dec("3.865"), Odds: dec("1.9227")},
			{MemberID: 3, Level: LevelLv1, LineTotal: dec("90"), HoldOnChild: dec("0"), WaterRate: dec("3.865"), Odds: dec("1.9227")},
		},
	}
	for i, chain := range cases {
		rows, err := ComputeShares(chain, false, dec("95"))
		if err != nil {
			t.Fatalf("case %d err: %v", i, err)
		}
		sum := decimal.Zero
		for _, r := range rows {
			sum = sum.Add(r.HoldRate)
		}
		if !sum.Equal(dec("100")) {
			t.Errorf("case %d sum = %s, want 100", i, sum)
		}
		// U 沿链向下递增（U_c = U_k + h_k），总控 U=0，最深代理 U = 100 − h_最深
		if !rows[0].UpperHoldSum.IsZero() {
			t.Errorf("case %d top U = %s, want 0", i, rows[0].UpperHoldSum)
		}
		for j := 1; j < len(rows); j++ {
			want := rows[j-1].UpperHoldSum.Add(rows[j-1].HoldRate)
			if !rows[j].UpperHoldSum.Equal(want) {
				t.Errorf("case %d level %d U = %s, want %s", i, rows[j].Level, rows[j].UpperHoldSum, want)
			}
		}
	}
}

// 占余归公司：剩余归公司而不是一级
func TestComputeSharesLeftoverToCompany(t *testing.T) {
	rows, err := ComputeShares(testLineChain(), true, dec("95"))
	if err != nil {
		t.Fatalf("err: %v", err)
	}
	for _, r := range rows {
		switch r.Level {
		case LevelLv1:
			if !r.HoldRate.Equal(dec("20")) {
				t.Errorf("lv1 hold = %s, want 20（占余归公司时一级只剩上级占成）", r.HoldRate)
			}
		case LevelCompany:
			if !r.HoldRate.Equal(dec("25")) {
				t.Errorf("company hold = %s, want 25（5 + 20 剩余）", r.HoldRate)
			}
		}
	}
}

// 配置矛盾：T < P + childT 时剩余为负，总额不变（100），由占余归吸收
func TestComputeSharesBadChain(t *testing.T) {
	_, err := ComputeShares([]ShareNode{
		{MemberID: 1, Level: LevelMember},
		{MemberID: 2, Level: 3, LineTotal: dec("50"), HoldOnChild: dec("50")},
		{MemberID: 3, Level: 4, LineTotal: dec("90"), HoldOnChild: dec("20")}, // 链尾不是一级
	}, false, dec("95"))
	if err == nil {
		t.Fatal("链尾非一级应报错")
	}
}
