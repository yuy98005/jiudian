package report

import (
	"context"
	"errors"
	"testing"
	"time"

	"daxin-server/internal/bet"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

func placeCategoryBet(t *testing.T, tx *gorm.DB, memberID, parentID int64, parentLevel int, lv1ID int64,
	gameID, betNo, marketID int, category, item string, stake, result decimal.Decimal, memberWater decimal.Decimal,
	settled bool, createdAt time.Time) {
	t.Helper()
	if err := tx.Exec(`INSERT INTO bet_item_setting_map
		(game_id, bet_no, bet_market_id, bet_market_name, item_name, setting_market_id)
		VALUES (?, ?, ?, ?, ?, ?)
		ON CONFLICT (game_id, bet_no) DO UPDATE
		SET bet_market_id = EXCLUDED.bet_market_id,
		    bet_market_name = EXCLUDED.bet_market_name,
		    item_name = EXCLUDED.item_name`,
		gameID, betNo, marketID, category, item, marketID).Error; err != nil {
		t.Fatalf("map %d/%d: %v", gameID, betNo, err)
	}
	chain := []bet.ShareNode{
		{MemberID: memberID, Level: bet.LevelMember, WaterRate: memberWater, Odds: decimal.RequireFromString("1.9")},
		{MemberID: parentID, Level: parentLevel, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: lv1ID, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatalf("ComputeShares: %v", err)
	}
	status := 0
	payout := decimal.Zero
	waterMoney := decimal.Zero
	profit := decimal.Zero
	net := decimal.Zero
	resultStatus := ""
	if settled {
		status = 1
		payout = stake.Add(result)
		waterMoney = stake.Mul(memberWater).Div(decimal.NewFromInt(100))
		profit = result
		net = result.Add(waterMoney)
		if result.IsPositive() {
			resultStatus = "赢"
		} else {
			resultStatus = "输"
		}
	}
	var betID int64
	err = tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, bet_no_name, market_type_id, odds, bet_money,
			total_money, water_rate, settle_status, result_status, result_money, water_money, profit_money, net_profit_money, created_at)
		VALUES (?, ?, '20261217001', ?, ?, ?, 1.9, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
		RETURNING id`,
		memberID, gameID, betNo, item, marketID, stake, stake, memberWater, status, resultStatus,
		payout, waterMoney, profit, net, createdAt).Scan(&betID).Error
	if err != nil {
		t.Fatalf("insert category bet: %v", err)
	}
	for _, share := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`,
			betID, share.Level, share.MemberID, share.HoldRate, share.UpperHoldSum, share.WaterRate, share.Odds).Error; err != nil {
			t.Fatalf("insert share: %v", err)
		}
	}
	if !settled {
		return
	}
	results := bet.ComputeShareResults(uint64(betID), shares, stake, result, memberWater, result.IsPositive())
	for _, row := range results {
		if err := tx.Exec(`INSERT INTO bet_share_results (bet_id, level, result_money, water_money, commission_diff,
				odds_diff, profit, total_profit, hold_turnover, profit_turnover)
			VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
			betID, row.Level, row.ResultMoney, row.WaterMoney, row.CommissionDiff, row.OddsDiff, row.Profit, row.TotalProfit,
			row.HoldTurnover, row.ProfitTurnover).Error; err != nil {
			t.Fatalf("insert share result: %v", err)
		}
	}
}

func ledgerNamed(t *testing.T, data *LedgerData, name string) LedgerRow {
	t.Helper()
	var found *LedgerRow
	for i := range data.DataList {
		if data.DataList[i].CategoryName == name {
			if found != nil {
				t.Fatalf("category %s appears more than once", name)
			}
			row := data.DataList[i]
			found = &row
		}
	}
	if found == nil {
		names := make([]string, 0, len(data.DataList))
		for _, row := range data.DataList {
			names = append(names, row.CategoryName)
		}
		t.Fatalf("missing category %s in %v", name, names)
	}
	return *found
}

func ledgerHas(data *LedgerData, name string) bool {
	for _, row := range data.DataList {
		if row.CategoryName == name {
			return true
		}
	}
	return false
}

func TestLedgerSummaryGroupsPlaysAndExcludesSibling(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	day := businessReportDay(time.Now())
	at, err := time.ParseInLocation("2006-01-02 15:04:05", day+" 12:00:00", reportLocation)
	if err != nil {
		t.Fatal(err)
	}
	water := decimal.RequireFromString("2")
	stakeChampion := decimal.NewFromInt(2)
	stakeSize := decimal.NewFromInt(4)
	stakeOpen := decimal.NewFromInt(3)
	stakeSibling := decimal.NewFromInt(10)
	stakeOtherGame := decimal.NewFromInt(7)
	resultOf := func(stake decimal.Decimal) decimal.Decimal { return stake.Neg() }
	profitOf := func(stake decimal.Decimal) decimal.Decimal {
		return resultOf(stake).Add(stake.Mul(water).Div(decimal.NewFromInt(100)))
	}

	placeCategoryBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, 2001, 201101, 2011, "冠军", "冠军 1",
		stakeChampion, resultOf(stakeChampion), water, true, at)
	placeCategoryBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, 2001, 201201, 2012, "冠军大小", "冠军 大",
		stakeSize, resultOf(stakeSize), water, true, at)
	placeCategoryBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, 2001, 201101, 2011, "冠军", "冠军 1",
		stakeOpen, decimal.Zero, water, false, at.Add(time.Minute))
	placeCategoryBet(t, tx, tr.memberC, tr.agentC, 3, tr.lv1, 2001, 201301, 2013, "亚军", "亚军 1",
		stakeSibling, resultOf(stakeSibling), water, true, at)
	placeCategoryBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, 2300, 1300101, 13001, "三军", "三军 1",
		stakeOtherGame, resultOf(stakeOtherGame), water, true, at)

	agentB, err := svc.Account(ctx, tr.agentB)
	if err != nil {
		t.Fatal(err)
	}
	lv1, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	agentC, err := svc.Account(ctx, tr.agentC)
	if err != nil {
		t.Fatal(err)
	}
	base := Query{StartDate: day, EndDate: day, ReportType: 1, GameIDs: []int{2001}, PageIndex: 1, PageSize: 100, SettleStatus: 1}
	settled, err := svc.Ledger(ctx, agentB, base)
	if err != nil {
		t.Fatalf("settled ledger: %v", err)
	}
	if settled.RecordCount != 2 || len(settled.DataList) != 4 {
		t.Fatalf("settled rows record=%d list=%d, want 2 data rows plus subtotal and total", settled.RecordCount, len(settled.DataList))
	}
	if settled.CurrentLevel != 3 || settled.ChildLevel != LevelMember || settled.PathInfo.ReportName != "分类账" {
		t.Fatalf("ledger level/name = %d/%d/%s", settled.CurrentLevel, settled.ChildLevel, settled.PathInfo.ReportName)
	}
	champion := ledgerNamed(t, settled, "冠军")
	size := ledgerNamed(t, settled, "冠军大小")
	if ledgerHas(settled, "亚军") || ledgerHas(settled, "三军") {
		t.Fatal("agent B ledger includes a sibling line or another game")
	}
	if champion.BetNo != 0 || champion.ChildType != ChildTypeLedgerCategory || champion.MarketCategoryId != 2011 ||
		champion.GameId != 2001 || champion.ChildId != 0 || champion.BetCount != 1 ||
		!moneyEqual(champion.BetMoney, stakeChampion) || !moneyEqual(champion.MemberWaterMoney, stakeChampion.Mul(water).Div(decimal.NewFromInt(100))) ||
		!moneyEqual(champion.MemberResultMoney, resultOf(stakeChampion)) || !moneyEqual(champion.MemberProfitMoney, profitOf(stakeChampion)) {
		t.Fatalf("冠军 row = %+v", champion)
	}
	if size.MarketCategoryId != 2012 || size.BetCount != 1 || !moneyEqual(size.BetMoney, stakeSize) ||
		!moneyEqual(size.MemberProfitMoney, profitOf(stakeSize)) {
		t.Fatalf("冠军大小 row = %+v", size)
	}
	var hold decimal.Decimal
	if err := tx.Raw(`SELECT COALESCE(SUM(s.hold_rate * b.total_money / 100), 0)
		FROM bets b JOIN bet_shares s ON s.bet_id = b.id AND s.member_id = ?
		WHERE b.member_id = ? AND b.bet_no = ? AND b.settle_status = 1 AND b.game_id = 2001`,
		tr.agentB, tr.memberB, 201101).Scan(&hold).Error; err != nil {
		t.Fatal(err)
	}
	if !hold.GreaterThan(decimal.Zero) || !moneyEqual(champion.ParentHoldMoney, hold) {
		t.Fatalf("冠军占成 = %s, want %s", decimal.Decimal(champion.ParentHoldMoney), hold)
	}
	subtotal, total := settled.DataList[len(settled.DataList)-2], settled.DataList[len(settled.DataList)-1]
	if subtotal.CategoryName != "" || total.CategoryName != "" || subtotal.BetCount != 2 || total.BetCount != 2 ||
		!moneyEqual(total.BetMoney, stakeChampion.Add(stakeSize)) ||
		!moneyEqual(total.MemberProfitMoney, profitOf(stakeChampion).Add(profitOf(stakeSize))) ||
		!decimal.Decimal(total.TotalResult).IsZero() || decimal.Decimal(subtotal.TotalResult).IsZero() {
		t.Fatalf("footer subtotal/total = %+v / %+v", subtotal, total)
	}

	openQ := base
	openQ.SettleStatus = 0
	open, err := svc.Ledger(ctx, agentB, openQ)
	if err != nil {
		t.Fatalf("unsettled ledger: %v", err)
	}
	if open.RecordCount != 1 || ledgerHas(open, "冠军大小") || ledgerHas(open, "亚军") {
		t.Fatalf("unsettled record=%d names leaked settled rows", open.RecordCount)
	}
	openChampion := ledgerNamed(t, open, "冠军")
	if openChampion.BetCount != 1 || !moneyEqual(openChampion.BetMoney, stakeOpen) ||
		!moneyEqual(openChampion.MemberResultMoney, decimal.Zero) || !moneyEqual(openChampion.MemberWaterMoney, decimal.Zero) ||
		!moneyEqual(openChampion.MemberProfitMoney, decimal.Zero) || !decimal.Decimal(openChampion.ParentHoldMoney).GreaterThan(decimal.Zero) {
		t.Fatalf("unsettled 冠军 = %+v", openChampion)
	}

	drill := base
	drill.MarketCategoryID = 2011
	drilled, err := svc.Ledger(ctx, agentB, drill)
	if err != nil {
		t.Fatalf("drill: %v", err)
	}
	if drilled.RecordCount != 1 {
		t.Fatalf("drill record=%d, want the one settled 冠军 item", drilled.RecordCount)
	}
	item := ledgerNamed(t, drilled, "冠军 1")
	if item.BetNo != 201101 || item.ChildType != ChildTypeLedgerItem || item.MarketCategoryId != 2011 ||
		item.GameId != 2001 || item.BetCount != 1 || !moneyEqual(item.BetMoney, stakeChampion) ||
		!moneyEqual(item.MemberProfitMoney, profitOf(stakeChampion)) {
		t.Fatalf("drilled item = %+v", item)
	}

	emptyDay := at.AddDate(0, 0, -3).Format("2006-01-02")
	empty, err := svc.Ledger(ctx, agentB, Query{StartDate: emptyDay, EndDate: emptyDay, SettleStatus: 1, GameIDs: []int{2001}})
	if err != nil {
		t.Fatalf("empty day: %v", err)
	}
	if empty.RecordCount != 0 || len(empty.DataList) != 0 {
		t.Fatalf("empty day record=%d list=%d, want a business empty list", empty.RecordCount, len(empty.DataList))
	}

	wide := base
	wideSettled, err := svc.Ledger(ctx, lv1, wide)
	if err != nil {
		t.Fatal(err)
	}
	if wideSettled.RecordCount != 3 || !ledgerHas(wideSettled, "亚军") {
		t.Fatalf("level-1 ledger record=%d, want both direct lines", wideSettled.RecordCount)
	}
	onlySibling, err := svc.Ledger(ctx, agentC, base)
	if err != nil {
		t.Fatal(err)
	}
	if onlySibling.RecordCount != 1 || ledgerHas(onlySibling, "冠军") || !ledgerHas(onlySibling, "亚军") {
		t.Fatalf("agent C should see only 亚军, record=%d", onlySibling.RecordCount)
	}
	otherGame, err := svc.Ledger(ctx, agentB, Query{StartDate: day, EndDate: day, SettleStatus: 1, GameIDs: []int{2300}})
	if err != nil {
		t.Fatal(err)
	}
	if otherGame.RecordCount != 1 || !ledgerHas(otherGame, "三军") || ledgerHas(otherGame, "冠军") {
		t.Fatalf("2300 ledger record=%d", otherGame.RecordCount)
	}
	if _, err := svc.Ledger(ctx, agentB, Query{StartDate: day, EndDate: day, SettleStatus: 1, ParentID: tr.agentC, GameIDs: []int{2001}}); !errors.Is(err, ErrForbidden) {
		t.Fatalf("sibling parent drill err = %v, want forbidden", err)
	}
}
