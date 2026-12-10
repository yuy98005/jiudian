package bet

import (
	"context"
	"fmt"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 复现真实测试线（docs/data/golden/test-line-20261210.json bet 3675442）：
// 一级线 90（给 agent2 线 50、吃 20）→ agent2（吃会员 50）→ 会员 C 盘退水 3.0。
// 冠军双 2 元，C 盘赔率 1.9227，中奖。golden 期望：
//   会员 R=1.8454；L3 result −0.9227 water −0.02135；L2 result −0.73816 water −0.03092；L1 result −0.092275 water −0.003865
func setupTestLine(t *testing.T, tx *gorm.DB) (memberID int64) {
	t.Helper()
	suffix := time.Now().UnixNano()
	insert := func(level int, parentID int64, handicap int) int64 {
		var id int64
		name := fmt.Sprintf("tl%d_%d", level, suffix)
		err := tx.Raw(`INSERT INTO accounts (account, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, 0, ?) RETURNING member_id`, name+fmt.Sprint(parentID), level, parentID, handicap).Scan(&id).Error
		if err != nil {
			t.Fatalf("insert account level %d: %v", level, err)
		}
		return id
	}
	lv1ID := insert(2, 0, 1)
	agent2ID := insert(3, lv1ID, 1)
	memberID = insert(11, agent2ID, 3) // C 盘
	if err := tx.Exec(`UPDATE accounts SET balance = 100 WHERE member_id = ?`, memberID).Error; err != nil {
		t.Fatal(err)
	}
	// 线总占成
	for _, row := range [][2]any{{lv1ID, "90"}, {agent2ID, "50"}} {
		if err := tx.Exec(`INSERT INTO account_hold_line (member_id, balance_group, total_hold_rate) VALUES (?, 1, ?)`,
			row[0], row[1]).Error; err != nil {
			t.Fatal(err)
		}
	}
	// 上级占成（keyed by 下级）：一级吃 agent2 线 20；agent2 吃会员线 50
	for _, row := range [][2]any{{agent2ID, "20"}, {memberID, "50"}} {
		if err := tx.Exec(`INSERT INTO account_parent_hold (child_member_id, game_id, parent_hold_rate, effective_from)
			VALUES (?, 2001, ?, '2020-01-01')`, row[0], row[1]).Error; err != nil {
			t.Fatal(err)
		}
	}
	// 会员退水下调到 3.0（满水 3.865，差额归 agent2）
	if err := tx.Exec(`INSERT INTO account_water (member_id, game_id, setting_market_id, handicap_id, water_rate)
		VALUES (?, 2001, 21002, 3, '3.0')`, memberID).Error; err != nil {
		t.Fatal(err)
	}
	return memberID
}

func TestTestLineEndToEnd(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := setupTestLine(t, tx)

	periodNo := "20200101001"
	numbers := []int{2, 1, 3, 4, 5, 6, 7, 8, 9, 10} // 冠军 2 = 双，中奖
	drawTS, _ := draw.PeriodDrawUnix(2001, periodNo)
	provider := &fakeDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
	}
	svc := newTestBetService(t, tx, provider)

	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 201302, BetNoFullName: "冠军-双",
			Odds: decimal.RequireFromString("1.9227"), BetMoney: decimal.RequireFromString("2"),
		}},
	})
	if err != nil {
		t.Fatalf("place: %v", err)
	}
	item := outcome.Data.BetItems[0]
	if outcome.Status != 1 || item.Status != 1 {
		t.Fatalf("下注被拒: %+v", item)
	}

	// 1. 分层快照核验
	var shares []BetShare
	if err := tx.Where("bet_id = ?", item.BetID).Order("level").Find(&shares).Error; err != nil {
		t.Fatal(err)
	}
	wantShares := map[int]struct{ h, u, w string }{
		0: {"5", "0", "3.865"},
		1: {"5", "5", "3.865"},
		2: {"40", "10", "3.865"},
		3: {"50", "50", "3.865"},
	}
	if len(shares) != len(wantShares) {
		t.Fatalf("shares len = %d, want %d: %+v", len(shares), len(wantShares), shares)
	}
	for _, s := range shares {
		w := wantShares[s.Level]
		if !s.HoldRate.Equal(decimal.RequireFromString(w.h)) || !s.UpperHoldSum.Equal(decimal.RequireFromString(w.u)) {
			t.Errorf("level %d h=%s u=%s want h=%s u=%s", s.Level, s.HoldRate, s.UpperHoldSum, w.h, w.u)
		}
		if !s.WaterRate.Equal(decimal.RequireFromString(w.w)) {
			t.Errorf("level %d water=%s want %s", s.Level, s.WaterRate, w.w)
		}
	}
	// 会员退水 = 3.0（下调后）
	var betRow Bet
	if err := tx.Where("id = ?", item.BetID).First(&betRow).Error; err != nil {
		t.Fatal(err)
	}
	if !betRow.WaterRate.Equal(decimal.RequireFromString("3.0")) {
		t.Errorf("会员退水 = %s, want 3.0", betRow.WaterRate)
	}
	if betRow.SettingMarketID != 21002 {
		t.Errorf("setting_market_id = %d, want 21002", betRow.SettingMarketID)
	}

	// 2. 结算
	// 结算 worker 时间要晚于开奖时间
	settleSvc := NewSettlementService(tx, provider, nil)
	settleSvc.now = func() time.Time { return time.Unix(drawTS+10, 0) }
	settled, err := settleSvc.SettleDue(context.Background())
	if err != nil {
		t.Fatalf("settle: %v", err)
	}
	if settled != 1 {
		t.Fatalf("settled = %d, want 1", settled)
	}

	// 3. 会员结果（精度：不 Round 到 2 位）
	if err := tx.Where("id = ?", item.BetID).First(&betRow).Error; err != nil {
		t.Fatal(err)
	}
	if diff := betRow.ProfitMoney.Sub(decimal.RequireFromString("1.8454")).Abs(); diff.GreaterThan(decimal.RequireFromString("0.000001")) {
		t.Errorf("会员 R = %s, want 1.8454", betRow.ProfitMoney)
	}

	// 4. 分层结果对照 golden
	var results []BetShareResult
	if err := tx.Where("bet_id = ?", item.BetID).Find(&results).Error; err != nil {
		t.Fatal(err)
	}
	tol := decimal.RequireFromString("0.00001")
	wantResults := map[int]struct{ result, water string }{
		3: {"-0.9227", "-0.02135"},
		2: {"-0.73816", "-0.03092"},
		1: {"-0.092275", "-0.003865"},
	}
	seen := 0
	for _, r := range results {
		w, ok := wantResults[r.Level]
		if !ok {
			continue
		}
		seen++
		if diff := r.ResultMoney.Sub(decimal.RequireFromString(w.result)).Abs(); diff.GreaterThan(tol) {
			t.Errorf("level %d result = %s, want %s", r.Level, r.ResultMoney, w.result)
		}
		if diff := r.WaterMoney.Sub(decimal.RequireFromString(w.water)).Abs(); diff.GreaterThan(tol) {
			t.Errorf("level %d water = %s, want %s", r.Level, r.WaterMoney, w.water)
		}
	}
	if seen != 3 {
		t.Fatalf("分账结果行数不对: %d", seen)
	}
	// 佣金差：agent2 赚水 S×(3.865−3.0)×U/10000 = 2×0.865×50/10000 = 0.00865
	for _, r := range results {
		if r.Level == 3 {
			if diff := r.CommissionDiff.Sub(decimal.RequireFromString("0.00865")).Abs(); diff.GreaterThan(tol) {
				t.Errorf("agent2 佣金差 = %s, want 0.00865", r.CommissionDiff)
			}
		}
	}
	// 恒等式：Σ结果分担 = −R，Σ退水分担 = −会员退水
	sumR, sumW := decimal.Zero, decimal.Zero
	for _, r := range results {
		sumR = sumR.Add(r.ResultMoney)
		sumW = sumW.Add(r.WaterMoney)
	}
	if diff := sumR.Add(betRow.ProfitMoney).Abs(); diff.GreaterThan(tol) {
		t.Errorf("Σ结果分担 %s ≠ −R %s", sumR, betRow.ProfitMoney.Neg())
	}
	if diff := sumW.Add(betRow.WaterMoney).Abs(); diff.GreaterThan(tol) {
		t.Errorf("Σ退水分担 %s ≠ −会员退水 %s", sumW, betRow.WaterMoney.Neg())
	}
}
