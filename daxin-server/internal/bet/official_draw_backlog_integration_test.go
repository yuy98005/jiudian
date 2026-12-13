package bet

import (
	"context"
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

func TestOfficialDrawDrillColdBacklog(t *testing.T) {
	if !strings.HasPrefix(os.Getenv("DAXIN_DATABASE_URL"), "host=/tmp/daxin-riz1312-") {
		t.Skip("requires the private draw recovery PostgreSQL socket")
	}
	tx := betIntegrationDB(t).Begin()
	if tx.Error != nil {
		t.Fatal(tx.Error)
	}
	defer tx.Rollback()

	const game = 2001
	const missing, newer = "20200101001", "20200101002"
	const codes = "06,01,02,03,04,05,07,08,09,10"
	var latest, history atomic.Int32
	var recovered atomic.Bool
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/kaijiang/ygsc.json":
			latest.Add(1)
			fmt.Fprintf(w, `{"issue":%q,"draw_code":%q}`, newer, codes)
		case "/kaijiang/history/ygsc.json":
			history.Add(1)
			if recovered.Load() {
				fmt.Fprintf(w, `{"data":{"list":[{"pc_issue":[%q],"draw_code":%q}]}}`, missing+"期", codes)
			} else {
				fmt.Fprint(w, `{"data":{"list":[]}}`)
			}
		default:
			http.NotFound(w, r)
		}
	}))
	defer upstream.Close()

	memberID := createBetTestAccount(t, tx, "0")
	rows := make([]Bet, 101)
	for i := range rows {
		rows[i] = Bet{
			MemberID: memberID, SerialNo: int64(132300 + i), GameID: game, PeriodNo: missing,
			BetNo: 201201, MarketTypeID: 2012, BetNoName: "Champion big",
			Odds: decimal.NewFromInt(2), BetMoney: decimal.NewFromInt(10),
			UnitCount: 1, TotalMoney: decimal.NewFromInt(10), WaterRate: decimal.NewFromInt(1),
			HandicapID: 1, FinanceSnapshot: json.RawMessage(`{}`), BetStatus: 1,
		}
	}
	rows[100].PeriodNo = newer
	if err := tx.Create(&rows).Error; err != nil {
		t.Fatal(err)
	}
	insertDirectCompanyShares(t, tx, rows...)

	ctx := context.Background()
	store := draw.NewGormResultStore(tx)
	settlement := NewSettlementService(tx, draw.NewService(draw.NewOfficial(upstream.URL, nil), store), nil)
	assertDraw := func(period, source string) {
		t.Helper()
		got, err := store.FindResult(ctx, game, period)
		if err != nil || (source == "" && got != nil) ||
			(source != "" && (got == nil || got.Source != source || got.Codes != codes)) {
			t.Fatalf("game=%d period=%s, expected source=%q; result=%+v err=%v", game, period, source, got, err)
		}
	}
	settle := func(want int) {
		t.Helper()
		got, err := settlement.SettleDue(ctx)
		if err != nil || got != want {
			t.Fatalf("settled=%d err=%v; want %d", got, err, want)
		}
	}
	assertPending := func(want int64) {
		t.Helper()
		var count int64
		err := tx.Model(&Bet{}).Where("member_id = ? AND period_no = ? AND settle_status = 0", memberID, missing).Count(&count).Error
		if err != nil || count != want {
			t.Fatalf("older pending=%d err=%v; want %d", count, err, want)
		}
	}
	assertLedger := func(want int64) {
		t.Helper()
		for _, kind := range []string{"payout", "water"} {
			var count, distinct int64
			query := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = ?", memberID, kind)
			if err := query.Count(&count).Error; err != nil {
				t.Fatal(err)
			}
			if err := query.Distinct("ref_id").Count(&distinct).Error; err != nil || count != want || distinct != want {
				t.Fatalf("%s rows=%d distinct=%d err=%v; want %d", kind, count, distinct, err, want)
			}
		}
	}

	assertDraw(missing, "")
	assertDraw(newer, "")
	settle(0)
	assertDraw(newer, "") // First sweep cached the latest response but did not pre-materialize it.
	if latest.Load() != 1 || history.Load() != 1 {
		t.Fatalf("first sweep latest=%d history=%d; want one each", latest.Load(), history.Load())
	}
	settle(1)
	assertDraw(newer, "official")
	assertDraw(missing, "")
	assertPending(100)
	assertLedger(1)
	t.Logf("game=%d first/second sweeps settled=0/1; older pending=100; latest=%d history=%d", game, latest.Load(), history.Load())

	time.Sleep(1600 * time.Millisecond) // Let the real per-game throttle reopen for history recovery.
	recovered.Store(true)
	settle(100)
	assertDraw(missing, "official_history")
	assertPending(0)
	settle(0)
	assertLedger(101)
	t.Log("history recovery settled 100; replay settled 0; 101 unique payout and 101 unique water entries")
}
