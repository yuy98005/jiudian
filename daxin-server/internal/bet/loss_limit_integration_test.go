package bet

import (
	"context"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
)

func TestPlaceRejectsAfterDailySettledLossReachesLimit(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	member := createBetTestAccount(t, tx, "1000")
	other := createBetTestAccount(t, tx, "1000")
	if err := tx.Exec(`UPDATE accounts SET max_lost_money = 396.54 WHERE member_id = ?`, member).Error; err != nil {
		t.Fatal(err)
	}

	provider := &fakeDrawProvider{}
	svc := newTestBetService(t, tx, provider)
	now := time.Date(2026, 1, 5, 10, 0, 0, 0, platformLocation)
	svc.SetClock(func() time.Time { return now })
	settlement := NewSettlementService(tx, provider, nil)
	settlement.SetClock(svc.now)
	request := func(period string) PlaceRequest {
		provider.period = &draw.Period{GameID: 2001, PeriodNo: period}
		return PlaceRequest{GameID: 2001, PeriodNo: period, BetItems: []PlaceItem{
			{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.NewFromInt(200)},
		}}
	}
	place := func(memberID int64, req PlaceRequest) {
		t.Helper()
		outcome, err := svc.Place(ctx, memberID, req)
		if err != nil || outcome == nil || outcome.Status != 1 || outcome.Data == nil ||
			len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].BetID == 0 {
			t.Fatalf("expected placement for %s: outcome=%+v err=%v", req.PeriodNo, outcome, err)
		}
	}

	for _, period := range []string{"20260105001", "20260105002"} {
		place(member, request(period))
		drawAt, err := draw.PeriodDrawUnix(2001, period)
		if err != nil {
			t.Fatal(err)
		}
		provider.result = &draw.Result{
			GameID: 2001, PeriodNo: period, Numbers: []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10},
			DrawTime: time.Unix(drawAt, 0),
		}
		if count, err := settlement.SettleDue(ctx); err != nil || count != 1 {
			t.Fatalf("settle %s: count=%d err=%v", period, count, err)
		}
	}

	var net decimal.Decimal
	if err := tx.Raw(`SELECT SUM(net_profit_money) FROM bets WHERE member_id = ?`, member).Row().Scan(&net); err != nil ||
		!net.Equal(decimal.RequireFromString("-396.54")) {
		t.Fatalf("fixture must hit the exact threshold: net=%s err=%v", net, err)
	}
	req := request("20260105003")
	assertDoBetRejection(t, svc, member, req, "用户当前账号已达亏损限额")
	var count int64
	if err := tx.Model(&Bet{}).Where("member_id = ?", member).Count(&count).Error; err != nil || count != 2 {
		t.Fatalf("rejected member has %d bets, want 2: err=%v", count, err)
	}
	place(other, req)

	now = now.AddDate(0, 0, 1)
	place(member, request("20260106001"))
}

func TestPlaceRejectsSiblingAfterAncestorSettledShareLoss(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	agent := createBetChainAccount(t, tx, 2, 0, 0, "1000", "90")
	winner := createBetChainAccount(t, tx, 11, agent, 2, "1000", "0")
	sibling := createBetChainAccount(t, tx, 11, agent, 2, "1000", "0")
	outside := createBetTestAccount(t, tx, "1000")
	limit := decimal.NewFromInt(5)
	if err := tx.Exec(`UPDATE accounts SET max_lost_money = ? WHERE member_id = ?`, limit, agent).Error; err != nil {
		t.Fatal(err)
	}

	provider := &fakeDrawProvider{}
	svc := newTestBetService(t, tx, provider)
	now := time.Date(2026, 1, 5, 10, 0, 0, 0, platformLocation)
	svc.SetClock(func() time.Time { return now })
	settlement := NewSettlementService(tx, provider, nil)
	settlement.SetClock(svc.now)
	request := func(period string) PlaceRequest {
		provider.period = &draw.Period{GameID: 2001, PeriodNo: period}
		return PlaceRequest{GameID: 2001, PeriodNo: period, BetItems: []PlaceItem{
			{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.NewFromInt(20)},
		}}
	}
	place := func(id int64, req PlaceRequest) uint64 {
		t.Helper()
		out, err := svc.Place(ctx, id, req)
		if err != nil || out == nil || out.Status != 1 || out.Data == nil ||
			len(out.Data.BetItems) != 1 || out.Data.BetItems[0].BetID == 0 {
			t.Fatalf("fixture placement not accepted: outcome=%+v err=%v", out, err)
		}
		return out.Data.BetItems[0].BetID
	}

	const first = "20260105001"
	betID := place(winner, request(first))
	drawAt, err := draw.PeriodDrawUnix(2001, first)
	if err != nil {
		t.Fatal(err)
	}
	provider.result = &draw.Result{GameID: 2001, PeriodNo: first,
		Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawAt, 0)}
	if count, err := settlement.SettleDue(ctx); err != nil || count != 1 {
		t.Fatalf("fixture settlement: count=%d err=%v", count, err)
	}
	var share BetShareResult
	if err := tx.Table("bet_share_results r").Select("r.*").
		Joins("JOIN bet_shares s ON s.bet_id = r.bet_id AND s.level = r.level").
		Where("r.bet_id = ? AND s.member_id = ?", betID, agent).Take(&share).Error; err != nil {
		t.Fatal(err)
	}
	if share.ResultMoney.GreaterThan(limit.Neg()) || share.TotalProfit.GreaterThan(limit.Neg()) {
		t.Fatalf("fixture did not cross limit: limit=%s result=%s total=%s", limit, share.ResultMoney, share.TotalProfit)
	}
	var reached bool
	if err := tx.Raw("SELECT is_loss_limited FROM accounts WHERE member_id = ?", agent).Row().Scan(&reached); err != nil {
		t.Fatal(err)
	}
	if reached {
		t.Fatal("settlement must not set is_loss_limited")
	}

	next := request("20260105002")
	assertDoBetRejection(t, svc, sibling, next, "上级账号已达亏损限额")
	var persisted int64
	if err := tx.Model(&Bet{}).Where("member_id = ? AND period_no = ?", sibling, next.PeriodNo).
		Count(&persisted).Error; err != nil || persisted != 0 {
		t.Fatalf("rejected sibling persisted %d bets: err=%v", persisted, err)
	}
	var siblingLogs int64
	if err := tx.Model(&balanceLog{}).Where("member_id = ?", sibling).Count(&siblingLogs).Error; err != nil || siblingLogs != 0 {
		t.Fatalf("rejected sibling wrote %d balance logs: err=%v", siblingLogs, err)
	}
	place(outside, next)
	var gameOpen bool
	if err := tx.Raw("SELECT is_open FROM game_controls WHERE game_id = 2001").Row().Scan(&gameOpen); err != nil || !gameOpen {
		t.Fatalf("game control changed: open=%t err=%v", gameOpen, err)
	}
	if err := tx.Raw("SELECT is_loss_limited FROM accounts WHERE member_id = ?", agent).Row().Scan(&reached); err != nil || reached {
		t.Fatalf("loss gate wrote is_loss_limited: flag=%t err=%v", reached, err)
	}

	now = now.AddDate(0, 0, 1)
	place(sibling, request("20260106001"))
}
