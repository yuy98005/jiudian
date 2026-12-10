package monitor

import (
	"context"
	"fmt"
	"os"
	"testing"
	"time"

	"daxin-server/internal/bet"
	"daxin-server/internal/config"

	"github.com/shopspring/decimal"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func monitorDB(t *testing.T) *gorm.DB {
	t.Helper()
	if os.Getenv("DAXIN_RUN_DB_TESTS") != "1" {
		t.Skip("set DAXIN_RUN_DB_TESTS=1 to run PostgreSQL integration test")
	}
	cfg := config.Load()
	db, err := gorm.Open(postgres.Open(cfg.DatabaseURL), &gorm.Config{})
	if err != nil {
		t.Skipf("PostgreSQL unavailable: %v", err)
	}
	return db
}

func TestMonitorListIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	seq := 0
	insert := func(level int, parentID int64) int64 {
		var id int64
		seq++
		name := fmt.Sprintf("mn%d_%d_%d", level, suffix, seq)
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error; err != nil {
			t.Fatalf("insert account: %v", err)
		}
		return id
	}
	lv1 := insert(2, 0)
	agent := insert(3, lv1)
	member := insert(11, agent)

	// 落一注（占成 20/50/25/5）
	chain := []bet.ShareNode{
		{MemberID: member, Level: bet.LevelMember, WaterRate: decimal.NewFromInt(2), Odds: decimal.RequireFromString("1.9")},
		{MemberID: agent, Level: 3, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: lv1, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatal(err)
	}
	var betID int64
	if err := tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name, odds,
			bet_money, total_money, water_rate, bet_status, settle_status, created_at)
		VALUES (?, 2001, '20261210999', 201302, 21002, '冠军 双', 1.9, 2, 2, 2, 1, 0, now()) RETURNING id`, member).
		Scan(&betID).Error; err != nil {
		t.Fatalf("insert bet: %v", err)
	}
	for _, s := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`, betID, s.Level, s.MemberID, s.HoldRate, s.UpperHoldSum, s.WaterRate, s.Odds).Error; err != nil {
			t.Fatal(err)
		}
	}

	// 一级视角：能看到整条线的注单
	viewer, err := svc.Account(ctx, lv1)
	if err != nil {
		t.Fatal(err)
	}
	data, err := svc.List(ctx, viewer, Query{GameIDs: []int{2001}, PageIndex: 1, PageSize: 30})
	if err != nil {
		t.Fatalf("List: %v", err)
	}
	if data.Condition.RecordCount != 1 || len(data.BetList) != 1 {
		t.Fatalf("行数 = %d/%d, want 1", data.Condition.RecordCount, len(data.BetList))
	}
	row := data.BetList[0]
	if row.BetId != betID || row.GameName == "" || row.BetNoFullName != "冠军 双" {
		t.Errorf("行基础字段错误: %+v", row)
	}
	// HoldMoney = 一级实占 20% × 2 = 0.4
	if !decimal.Decimal(row.HoldMoney).Equal(decimal.RequireFromString("0.4")) {
		t.Errorf("HoldMoney = %s, want 0.4", decimal.Decimal(row.HoldMoney))
	}
	// Proxies：会员 + 3级 + 2级
	if len(row.Proxies) != 3 || row.Proxies[0].Account != row.MemberAccount {
		t.Fatalf("Proxies = %+v", row.Proxies)
	}
	if row.Proxies[1].HoldRate == nil || *row.Proxies[1].HoldRate != "50" {
		t.Errorf("3级占成 = %v, want 50", row.Proxies[1].HoldRate)
	}
	if row.HandicapName != "A盘" {
		t.Errorf("HandicapName = %s", row.HandicapName)
	}
	// 游戏列表勾选状态
	checked := 0
	for _, g := range data.GameList {
		if g.IsChecked {
			checked++
		}
	}
	if checked != 1 {
		t.Errorf("勾选游戏数 = %d, want 1", checked)
	}

	// 下级会员自己看不到别人的注单：用另一个无关会员验证
	other := insert(11, 0)
	otherViewer, _ := svc.Account(ctx, other)
	otherData, err := svc.List(ctx, otherViewer, Query{GameIDs: []int{2001}})
	if err != nil {
		t.Fatal(err)
	}
	if otherData.Condition.RecordCount != 0 {
		t.Errorf("无关会员可见注单 = %d, want 0", otherData.Condition.RecordCount)
	}

	// 期号过滤
	byPeriod, err := svc.List(ctx, viewer, Query{PeriodNo: "20261210999", GameIDs: []int{2001}})
	if err != nil || byPeriod.Condition.RecordCount != 1 {
		t.Errorf("期号过滤 = %d, err=%v", byPeriod.Condition.RecordCount, err)
	}
	emptyPeriod, err := svc.List(ctx, viewer, Query{PeriodNo: "20261210000", GameIDs: []int{2001}})
	if err != nil || emptyPeriod.Condition.RecordCount != 0 {
		t.Errorf("不存在期号应 0 行, got %d", emptyPeriod.Condition.RecordCount)
	}
}
