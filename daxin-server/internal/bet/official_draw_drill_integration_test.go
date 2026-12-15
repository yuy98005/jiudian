package bet

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"daxin-server/internal/draw"
	"github.com/shopspring/decimal"
)

func TestOfficialDrawDrill(t *testing.T) {
	if !strings.HasPrefix(os.Getenv("DAXIN_DATABASE_URL"), "host=/tmp/daxin-riz1312-") {
		t.Skip("use tools/verify_draw_recovery_1312.sh to run against a private PostgreSQL socket")
	}
	t.Run("newer_draw_materialized", func(t *testing.T) { runOfficialDrawDrill(t, false) })
	t.Run("both_draws_missing_locally", func(t *testing.T) { runOfficialDrawDrill(t, true) })
}

func runOfficialDrawDrill(t *testing.T, cold bool) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	if tx.Error != nil {
		t.Fatal(tx.Error)
	}
	defer tx.Rollback()

	const missed, newer = "20200101001", "20200101002"
	const winner, correction = "06,01,02,03,04,05,07,08,09,10", "01,02,03,04,05,06,07,08,09,10"
	var stage, requests atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		switch r.URL.Path {
		case "/kaijiang/ygsc.json":
			fmt.Fprintf(w, `{"issue":%q,"draw_code":%q}`, newer, winner)
		case "/kaijiang/history/ygsc.json":
			code := winner
			if stage.Load() == 2 {
				code = correction
			}
			if stage.Load() == 0 {
				fmt.Fprint(w, `{"data":{"list":[]}}`)
				return
			}
			fmt.Fprintf(w, `{"data":{"list":[{"pc_issue":[%q],"draw_code":%q}]}}`, missed+"期", code)
		default:
			http.NotFound(w, r)
		}
	}))
	defer server.Close()

	ctx := context.Background()
	store := draw.NewGormResultStore(tx)
	official := draw.NewOfficial(server.URL, draw.NewLocal())
	draws := draw.NewService(official, store)
	memberID := createBetTestAccount(t, tx, "980") // Two ten-unit stakes already debited.
	bets := []Bet{}
	for i, period := range []string{missed, newer} {
		row := Bet{
			MemberID: memberID, SerialNo: int64(131200 + i), GameID: 2001, PeriodNo: period,
			BetNo: 201201, MarketTypeID: 2012, BetNoName: "Champion big",
			Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.NewFromInt(10),
			UnitCount: 1, TotalMoney: decimal.NewFromInt(10), WaterRate: decimal.RequireFromString("0.865"),
			HandicapID: 1, FinanceSnapshot: json.RawMessage(`{}`), BetStatus: 1,
		}
		if err := tx.Create(&row).Error; err != nil {
			t.Fatal(err)
		}
		bets = append(bets, row)
	}
	shareSnapshot := []BetShare{
		{BetID: bets[0].ID, Level: 0, HoldRate: decimal.NewFromInt(50), UpperHoldSum: decimal.NewFromInt(50),
			WaterRate: decimal.NewFromInt(1), Odds: decimal.NewFromInt(2)},
		{BetID: bets[0].ID, Level: 2, HoldRate: decimal.NewFromInt(50), UpperHoldSum: decimal.NewFromInt(100),
			WaterRate: bets[0].WaterRate, Odds: bets[0].Odds},
	}
	if err := tx.Create(&shareSnapshot).Error; err != nil {
		t.Fatal(err)
	}
	insertDirectCompanyShares(t, tx, bets[1])
	settlement := NewSettlementService(tx, draws, nil)
	assertBet := func(index int, status int16, payout string) {
		t.Helper()
		var row Bet
		if err := tx.First(&row, bets[index].ID).Error; err != nil {
			t.Fatal(err)
		}
		if row.SettleStatus != status || row.ResultMoney.String() != payout {
			t.Fatalf("period=%s status=%d payout=%s; want status=%d payout=%s",
				row.PeriodNo, row.SettleStatus, row.ResultMoney, status, payout)
		}
	}
	settle := func(want int) {
		t.Helper()
		got, err := settlement.SettleDue(ctx)
		if err != nil || got != want {
			t.Fatalf("settled=%d err=%v; want %d", got, err, want)
		}
	}
	assertMoney := func(wantBalance string, wantLogs int64) {
		t.Helper()
		var account accountMoneyRow
		if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
			t.Fatal(err)
		}
		for _, kind := range []string{"payout", "water"} {
			var count int64
			if err := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = ?", memberID, kind).Count(&count).Error; err != nil {
				t.Fatal(err)
			}
			if count != wantLogs {
				t.Fatalf("%s count=%d, want %d", kind, count, wantLogs)
			}
		}
		if account.Balance.String() != wantBalance {
			t.Fatalf("balance=%s, want %s", account.Balance, wantBalance)
		}
	}
	if cold {
		settle(1)
		if requests.Load() != 2 {
			t.Fatalf("upstream requests=%d; expected one latest and one history lookup", requests.Load())
		}
		if r, err := store.FindResult(ctx, 2001, newer); r == nil || err != nil || r.Source != "official" {
			t.Fatalf("newer draw not persisted by settlement: result=%+v err=%v", r, err)
		}
		t.Logf("settled newer=%s with one latest and one history request, without prefetch", newer)
	} else {
		materializer := draw.NewService(draw.NewOfficial(server.URL, draw.NewLocal()), store)
		if r, err := materializer.Result(ctx, 2001, newer); err != nil || r == nil || r.Source != "official" {
			t.Fatalf("materialize newer: result=%+v err=%v", r, err)
		}
		settle(1)
	}
	assertMoney("999.9135", 1)
	assertBet(0, 0, "0")
	assertBet(1, 1, "19.827")
	if r, err := store.FindResult(ctx, 2001, missed); r != nil || err != nil {
		t.Fatalf("missing period unexpectedly stored: result=%+v err=%v", r, err)
	}
	t.Logf("missing=%s stayed pending; newer=%s settled, balance=999.9135", missed, newer)

	time.Sleep(1600 * time.Millisecond) // Respect the production official-source throttle.
	stage.Store(1)
	settle(1)
	assertMoney("1019.827", 2)
	assertBet(0, 1, "19.827")
	saved, err := store.FindResult(ctx, 2001, missed)
	if err != nil || saved == nil || saved.Codes != winner || saved.Source != "official_history" {
		t.Fatalf("late history readback: result=%+v err=%v", saved, err)
	}
	t.Logf("late recovery=%s source=%s balance=1019.827", missed, saved.Source)
	before := requests.Load()
	if r, err := draws.Result(ctx, 2001, missed); err != nil || r.Codes != winner || requests.Load() != before {
		t.Fatalf("duplicate read did not use persisted draw: result=%+v err=%v", r, err)
	}
	settle(0)
	assertMoney("1019.827", 2)

	stage.Store(2)
	corrected, err := draw.NewOfficial(server.URL, draw.NewLocal()).FetchResult(ctx, 2001, missed)
	if err != nil || corrected.Codes != correction {
		t.Fatalf("corrected official fixture: result=%+v err=%v", corrected, err)
	}
	var settledBet Bet
	if err := tx.First(&settledBet, bets[0].ID).Error; err != nil {
		t.Fatal(err)
	}
	readShares := func() []BetShareResult {
		t.Helper()
		var rows []BetShareResult
		if err := tx.Where("bet_id = ?", settledBet.ID).Order("level").Find(&rows).Error; err != nil {
			t.Fatal(err)
		}
		return rows
	}
	originalShares := readShares()
	if len(originalShares) != 2 || originalShares[0].Level != 0 || originalShares[1].Level != 2 {
		t.Fatalf("expected two settled share levels, got %+v", originalShares)
	}
	var storedSnapshot []BetShare
	if err := tx.Where("bet_id = ?", settledBet.ID).Find(&storedSnapshot).Error; err != nil {
		t.Fatal(err)
	}
	digest := func(result *draw.Result) string {
		t.Helper()
		raw, err := json.Marshal(result)
		if err != nil {
			t.Fatal(err)
		}
		return fmt.Sprintf("%x", sha256.Sum256(raw))
	}
	dir := t.TempDir()
	recordPath, err := ArchiveCorrectionPreview(dir, settledBet, *saved, *corrected, originalShares, storedSnapshot, digest(saved), digest(corrected))
	if err != nil {
		t.Fatal(err)
	}
	repeated, err := ArchiveCorrectionPreview(dir, settledBet, *saved, *corrected, originalShares, storedSnapshot, digest(saved), digest(corrected))
	if err != nil || repeated != recordPath {
		t.Fatalf("duplicate preview: path=%q err=%v", repeated, err)
	}
	assertMoney("1019.827", 2)
	assertBet(0, 1, "19.827")
	t.Log("archived original and proposed fixture evidence; duplicate preview reused the record without posting")
	audit, err := newCorrectionAudit(settledBet, *saved, *corrected, originalShares, storedSnapshot)
	if err != nil {
		t.Fatal(err)
	}
	delta := audit.delta()
	assertDelta := func(label string, got decimal.Decimal, want string) {
		t.Helper()
		if got.String() != want {
			t.Fatalf("%s delta=%s want=%s", label, got, want)
		}
	}
	if delta.member.statusFrom != "赢" || delta.member.statusTo != "输" {
		t.Fatalf("member status delta %q -> %q", delta.member.statusFrom, delta.member.statusTo)
	}
	assertDelta("member payout", delta.member.payout, "-19.827")
	assertDelta("member profit", delta.member.profit, "-19.827")
	assertDelta("member water", delta.member.water, "0")
	assertDelta("member net", delta.member.net, "-19.827")
	if len(delta.shares) != 2 || delta.shares[0].level != 0 || delta.shares[1].level != 2 {
		t.Fatalf("unexpected correction share deltas: %+v", delta.shares)
	}
	house, agent := delta.shares[0], delta.shares[1]
	assertDelta("house share result", house.resultMoney, "9.9135")
	assertDelta("house odds difference", house.oddsDiff, "-0.0865")
	assertDelta("house total profit", house.totalProfit, "9.827")
	assertDelta("house profit turnover", house.profitTurnover, "-9.9135")
	assertDelta("agent total profit", agent.totalProfit, "9.9135")
	assertDelta("agent profit turnover", agent.profitTurnover, "-19.827")
	for _, share := range delta.shares {
		assertDelta("share water", share.waterMoney, "0")
		assertDelta("share commission", share.commissionDiff, "0")
		assertDelta("hold turnover", share.holdTurnover, "0")
	}
	t.Log("read-only correction: member payout -19.827, water 0; total-profit deltas house +9.827, agent +9.9135")
	if err := store.SaveResult(ctx, corrected); err != nil {
		t.Fatal(err)
	}
	if event, err := settlement.settleOne(ctx, bets[0].ID, corrected); err != nil || event != nil {
		t.Fatalf("already-settled replay: event=%+v err=%v", event, err)
	}
	after, err := store.FindResult(ctx, 2001, missed)
	if err != nil || after == nil || after.Codes != winner {
		t.Fatalf("final draw changed: result=%+v err=%v", after, err)
	}
	assertMoney("1019.827", 2)
	assertBet(0, 1, "19.827")
	wantShares, _ := json.Marshal(originalShares)
	gotShares, _ := json.Marshal(readShares())
	if string(gotShares) != string(wantShares) {
		t.Fatal("original report share rows changed")
	}
	t.Log("repeat and attempted correction left final draw, payout, water, and balance unchanged")
}
