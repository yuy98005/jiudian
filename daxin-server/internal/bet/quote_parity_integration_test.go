package bet

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
)

// TestQuoteMatchesPlaceDecisions 证明下注页报价与接单使用同一批规则：
// 报价允许时用该赔率必然可接；报价拒绝时接单给出同一原因。
func TestQuoteMatchesPlaceDecisions(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()

	const game, betNo, periodNo = 2202, 431000, "20200101200"
	drawTS, err := draw.PeriodDrawUnix(game, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	numbers := []int{1, 2, 4, 5, 6, 7, 8, 9}
	provider := &fakeDrawProvider{
		period: &draw.Period{GameID: game, PeriodNo: periodNo},
		result: &draw.Result{GameID: game, PeriodNo: periodNo, Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
	}
	svc := newTestBetService(t, tx, provider)
	ctx := context.Background()

	setOdds := func(odds string) {
		t.Helper()
		if err := tx.Exec(`INSERT INTO game_odds_overrides (game_id,bet_no,odds,is_paused,updated_by)
			VALUES (?,?,?,0,'quote-parity') ON CONFLICT (game_id,bet_no)
			DO UPDATE SET odds=EXCLUDED.odds, is_paused=0`, game, betNo, odds).Error; err != nil {
			t.Fatal(err)
		}
	}
	quote := func() *QuoteData {
		t.Helper()
		out, err := svc.Quote(ctx, game, betNo, 1)
		if err != nil || out.Status != 1 {
			t.Fatalf("quote status=%d message=%s err=%v", out.Status, out.Message, err)
		}
		return out.Data
	}
	// 接单被整单拒绝时 Place 只返回 Status/Message，逐项拒绝才在 BetItems 里给原因。
	place := func(member int64, odds string) (int, string) {
		t.Helper()
		out, err := svc.Place(ctx, member, PlaceRequest{GameID: game, PeriodNo: periodNo,
			BetItems: []PlaceItem{{
				BetNo: betNo, Odds: decimal.RequireFromString(odds), BetMoney: decimal.NewFromInt(2),
				ChildItem:  json.RawMessage(`"01,02,03"`),
				ChildItems: json.RawMessage(`["01,02","01,03","02,03"]`),
			}}})
		if err != nil || out == nil {
			t.Fatalf("place outcome=%+v err=%v", out, err)
		}
		if out.Status != 1 {
			return out.Status, out.Message
		}
		if out.Data == nil || len(out.Data.BetItems) != 1 {
			t.Fatalf("accepted place without item: %+v", out)
		}
		return out.Data.BetItems[0].Status, out.Data.BetItems[0].FailReason
	}
	expectAgree := func(name string, wantAcceptable bool) {
		t.Helper()
		member := createBetTestAccount(t, tx, "100")
		q := quote()
		status, reason := place(member, q.Odds.String())
		if q.Acceptable != (status == 1) {
			t.Fatalf("%s: quote acceptable=%v but place status=%d reason=%s",
				name, q.Acceptable, status, reason)
		}
		if !q.Acceptable && q.Reason != reason {
			t.Fatalf("%s: quote reason=%q place reason=%q", name, q.Reason, reason)
		}
		if q.Acceptable != wantAcceptable {
			t.Fatalf("%s: acceptable=%v want %v (reason=%q)", name, q.Acceptable, wantAcceptable, q.Reason)
		}
		t.Logf("%s: acceptable=%v odds=%s reason=%q", name, q.Acceptable, q.Odds, q.Reason)
	}

	setOdds("5.8")
	expectAgree("open", true)

	// 报价随人工调赔变化；用旧赔率提交必须被拒，且不产生扣款。
	member := createBetTestAccount(t, tx, "100")
	setOdds("6.8")
	q := quote()
	if !q.Acceptable || q.Odds.String() != "6.8" {
		t.Fatalf("quote did not follow override: %+v", q)
	}
	if status, reason := place(member, "5.8"); status == 1 || reason != "赔率已变动，请确认后重新投注" {
		t.Fatalf("stale odds accepted: status=%d reason=%q", status, reason)
	}
	if status, reason := place(member, q.Odds.String()); status != 1 {
		t.Fatalf("quote odds rejected by place: status=%d reason=%q", status, reason)
	}
	t.Logf("stale: quote odds=6.8 old odds rejected; quoted odds accepted")

	setOdds("5.8")
	if err := tx.Exec(`INSERT INTO game_market_controls (game_id,market_type_id,is_paused)
		VALUES (?,4310,true) ON CONFLICT (game_id,market_type_id) DO UPDATE SET is_paused=true`, game).Error; err != nil {
		t.Fatal(err)
	}
	expectAgree("market paused", false)
	if err := tx.Exec(`UPDATE game_market_controls SET is_paused=false WHERE game_id=? AND market_type_id=4310`, game).Error; err != nil {
		t.Fatal(err)
	}

	if err := tx.Exec(`UPDATE game_controls SET is_open=false WHERE game_id=?`, game).Error; err != nil {
		t.Fatal(err)
	}
	expectAgree("game closed", false)
	if err := tx.Exec(`UPDATE game_controls SET is_open=true WHERE game_id=?`, game).Error; err != nil {
		t.Fatal(err)
	}

	provider.period.IsClosed = true
	expectAgree("period closed", false)
	provider.period.IsClosed = false

	out, err := svc.Quote(ctx, game, 999999, 1)
	if err != nil || out.Status != 2 || out.Message != "投注项不存在" {
		t.Fatalf("unknown bet no: %+v err=%v", out, err)
	}
	t.Log("unknown bet no: quote rejected with 投注项不存在")
}
