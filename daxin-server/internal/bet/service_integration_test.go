package bet

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"

	"daxin-server/internal/config"
	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

type fakeDrawProvider struct {
	period *draw.Period
	result *draw.Result
}

func (f *fakeDrawProvider) CurrentPeriod(ctx context.Context, gameID int) (*draw.Period, error) {
	return f.period, nil
}

func (f *fakeDrawProvider) Result(ctx context.Context, gameID int, periodNo string) (*draw.Result, error) {
	if f.result == nil {
		return nil, draw.ErrPeriodNotDrawn
	}
	return f.result, nil
}

func betIntegrationDB(t *testing.T) *gorm.DB {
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

func createBetTestAccount(t *testing.T, tx *gorm.DB, balance string) int64 {
	t.Helper()
	accountName := fmt.Sprintf("m3test_%d", time.Now().UnixNano())
	var memberID int64
	err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, balance)
		VALUES (?, ?, 11, ?) RETURNING member_id`, accountName, accountName, balance).Scan(&memberID).Error
	if err != nil {
		t.Fatalf("create account: %v", err)
	}
	return memberID
}

func newTestBetService(t *testing.T, tx *gorm.DB, provider drawProvider) *Service {
	t.Helper()
	odds, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	svc := NewService(tx, odds, provider)
	svc.now = func() time.Time { return time.Date(2026, 1, 5, 10, 0, 0, 0, time.Local) }
	return svc
}

func TestPlaceDeductsBalanceAndWritesLedgerInOneFlow(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "1000")
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)

	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 201101, BetNoFullName: "冠军-大",
			Odds: decimal.RequireFromString("9.9135"), BetMoney: decimal.RequireFromString("10"),
		}},
	})
	if err != nil {
		t.Fatalf("place: %v", err)
	}
	if outcome.Status != 1 || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("unexpected outcome: %+v", outcome)
	}

	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("990")) {
		t.Fatalf("balance=%s want 990", account.Balance)
	}
	var betCount, logCount int64
	tx.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount)
	tx.Model(&balanceLog{}).Where("member_id = ? AND change_type='bet'", memberID).Count(&logCount)
	if betCount != 1 || logCount != 1 {
		t.Fatalf("bet/log count=%d/%d want 1/1", betCount, logCount)
	}
}

func TestPlaceRejectsInvalidCombinationWithoutDeducting(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "100")
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2202, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)

	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2202, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 431000, Odds: decimal.RequireFromString("5.8"), BetMoney: decimal.RequireFromString("10"),
		}},
	})
	if err != nil {
		t.Fatalf("place: %v", err)
	}
	if outcome.Status != 1 || outcome.Data.BetItems[0].Status != 3 || outcome.Data.BetItems[0].FailReason != "连码选号格式错误" {
		t.Fatalf("unexpected outcome: %+v", outcome.Data.BetItems[0])
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("balance=%s want unchanged 100", account.Balance)
	}
}

func TestPlaceHappyCombinationDeductsPerCombination(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "100")
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2202, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)

	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2202, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 431000, Odds: decimal.RequireFromString("5.8"), BetMoney: decimal.RequireFromString("2"),
			ChildItem:  json.RawMessage(`"01,02,03"`),
			ChildItems: json.RawMessage(`["01,02","01,03","02,03"]`),
		}},
	})
	if err != nil {
		t.Fatalf("place: %v", err)
	}
	item := outcome.Data.BetItems[0]
	if outcome.Status != 1 || item.Status != 1 {
		t.Fatalf("unexpected outcome: %+v", item)
	}
	if !item.TotalMoney.Equal(decimal.RequireFromString("6")) {
		t.Fatalf("total money=%s want per-combination total 6", item.TotalMoney)
	}
	var row Bet
	if err := tx.Where("id = ?", item.BetID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if row.UnitCount != 3 || !row.TotalMoney.Equal(decimal.RequireFromString("6")) || len(row.CombinationItems) == 0 {
		t.Fatalf("row units=%d total=%s combo=%s", row.UnitCount, row.TotalMoney, row.CombinationItems)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("94")) {
		t.Fatalf("balance=%s want 94", account.Balance)
	}
}

func TestSettlementPaysWinAndWaterIdempotently(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "1000")
	periodNo := "20200101001"
	numbers := []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}
	drawTS, _ := draw.PeriodDrawUnix(2001, periodNo)
	provider := &fakeDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
	}
	svc := newTestBetService(t, tx, provider)
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("10"),
		}},
	})
	if err != nil || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("place outcome=%+v err=%v", outcome, err)
	}

	settlement := NewSettlementService(tx, provider, nil)
	settlement.now = svc.now
	settled, err := settlement.SettleDue(context.Background())
	if err != nil {
		t.Fatalf("settle: %v", err)
	}
	if settled != 1 {
		t.Fatalf("settled=%d want 1", settled)
	}

	var row Bet
	if err := tx.Where("member_id = ?", memberID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if row.SettleStatus != 1 || row.ResultStatus != "赢" {
		t.Fatalf("bet after settle: %+v", row)
	}
	// 精度对齐真实站（spec 2.4）：派彩/退水不按 2 位舍入，保留完整小数。
	for _, tc := range [][3]string{
		{"result_money", row.ResultMoney.String(), "19.827"},
		{"profit_money", row.ProfitMoney.String(), "9.827"},
		{"water_money", row.WaterMoney.String(), "0.0865"},
		{"net_profit_money", row.NetProfitMoney.String(), "9.9135"},
	} {
		if tc[1] != tc[2] {
			t.Fatalf("%s=%s want %s", tc[0], tc[1], tc[2])
		}
	}

	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("1009.9135")) {
		t.Fatalf("balance=%s want 1009.9135", account.Balance)
	}
	var payoutCount, waterCount int64
	tx.Model(&balanceLog{}).Where("member_id = ? AND change_type='payout'", memberID).Count(&payoutCount)
	tx.Model(&balanceLog{}).Where("member_id = ? AND change_type='water'", memberID).Count(&waterCount)
	if payoutCount != 1 || waterCount != 1 {
		t.Fatalf("ledger payout/water=%d/%d want 1/1", payoutCount, waterCount)
	}

	again, err := settlement.SettleDue(context.Background())
	if err != nil {
		t.Fatalf("settle again: %v", err)
	}
	if again != 0 {
		t.Fatalf("second settle count=%d want 0", again)
	}
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("1009.9135")) {
		t.Fatalf("balance after idempotency=%s want 1009.9135", account.Balance)
	}
}

func TestDynamicOddsOverrideAndBetShares(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()

	var parentID int64
	parentName := fmt.Sprintf("m3parent_%d", time.Now().UnixNano())
	if err := tx.Raw(`INSERT INTO accounts (account,nickname,member_level,total_hold_rate,balance)
		VALUES (?, ?, 2, 90, 0) RETURNING member_id`, parentName, parentName).Scan(&parentID).Error; err != nil {
		t.Fatalf("create parent: %v", err)
	}
	memberID := createBetTestAccount(t, tx, "100")
	if err := tx.Exec(`UPDATE accounts SET parent_id=?, parent_level=2 WHERE member_id=?`, parentID, memberID).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO game_odds_overrides (game_id,bet_no,odds,is_paused,updated_by)
		VALUES (2001,201201,2.5,0,'m3test')`).Error; err != nil {
		t.Fatal(err)
	}

	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("2.5"), BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil {
		t.Fatalf("place: %v", err)
	}
	if len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("override odds was not accepted: %+v", outcome.Data.BetItems)
	}
	var row Bet
	if err := tx.Where("member_id = ?", memberID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if !row.Odds.Equal(decimal.RequireFromString("2.5")) {
		t.Fatalf("odds=%s want DB override 2.5", row.Odds)
	}
	// 分层快照已由 finance_snapshot json 迁移为 bet_shares 正规表（W1）。
	// 一级 legacy total_hold_rate=90、无 parent_hold 行 → h_lv1 = 0 + 占余归 90；公司 5、总控 5。
	if !row.WaterRate.Equal(decimal.RequireFromString("0.865")) {
		t.Fatalf("member water=%s want 0.865（A 盘满水缺省）", row.WaterRate)
	}
	var shares []BetShare
	if err := tx.Where("bet_id = ?", row.ID).Order("level").Find(&shares).Error; err != nil {
		t.Fatal(err)
	}
	if len(shares) != 3 {
		t.Fatalf("shares len=%d want 3（总控/公司/一级）: %+v", len(shares), shares)
	}
	lv1 := shares[2]
	if lv1.Level != 2 || lv1.MemberID != parentID || !lv1.HoldRate.Equal(decimal.RequireFromString("90")) {
		t.Fatalf("lv1 share=%+v want parent hold 90", lv1)
	}
}

func TestMarketControlRejectsBetsWithoutChangingOdds(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	member := createBetTestAccount(t, tx, "100")
	period := "20200101001"
	svc := newTestBetService(t, tx, &fakeDrawProvider{period: &draw.Period{PeriodNo: period}})
	router := gin.New()
	NewAdminOddsHandler(tx, svc.odds, "test-key").RegisterRoutes(router)
	write := func(body, token string, want int) {
		t.Helper()
		req := httptest.NewRequest(http.MethodPost, "/api/admin/odds/market-status", bytes.NewBufferString(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("X-Admin-Token", token)
		res := httptest.NewRecorder()
		router.ServeHTTP(res, req)
		if res.Code != want {
			t.Fatalf("market status HTTP %d want %d: %s", res.Code, want, res.Body)
		}
	}
	const closeMarket = `{"gameId":2001,"marketTypeIds":[2012],"isPaused":true}`
	write(closeMarket, "", http.StatusUnauthorized)
	write(`{"gameId":2001,"marketTypeIds":[2012,99999],"isPaused":true}`, "test-key", http.StatusBadRequest)
	var controls int64
	if err := tx.Table("game_market_controls").Where("game_id = ? AND market_type_id = ?", 2001, 2012).
		Count(&controls).Error; err != nil || controls != 0 {
		t.Fatalf("unauthorized or invalid writes changed market controls: count=%d err=%v", controls, err)
	}
	getDeal := func(game int) *dealOddsResult {
		t.Helper()
		deal, ok, err := resolveDealOdds(tx, svc.odds, game, 201201, 1)
		if err != nil || !ok {
			t.Fatalf("resolve deal for %d: %v, %v", game, ok, err)
		}
		return deal
	}
	base := getDeal(2001)
	if base.IsPaused != 0 {
		t.Fatal("invalid batch must not pause the first market")
	}
	write(closeMarket, "test-key", http.StatusOK)
	place := func(game int, odds decimal.Decimal) PlaceItemResult {
		t.Helper()
		out, err := svc.Place(context.Background(), member, PlaceRequest{
			GameID: game, PeriodNo: period,
			BetItems: []PlaceItem{{BetNo: 201201, Odds: odds, BetMoney: decimal.NewFromInt(2)}},
		})
		if err != nil || out == nil || out.Data == nil || len(out.Data.BetItems) != 1 {
			t.Fatalf("place: %+v, %v", out, err)
		}
		return out.Data.BetItems[0]
	}
	if row := place(2001, base.Odds); row.Status == 1 || row.FailReason != "该投注项已停押" {
		t.Fatalf("closed market accepted bet or returned wrong reason: %+v", row)
	}
	if row := place(2002, getDeal(2002).Odds); row.Status != 1 {
		t.Fatalf("same market in another game was blocked: %+v", row)
	}
	write(`{"gameId":2001,"marketTypeIds":[2012],"isPaused":false}`, "test-key", http.StatusOK)
	if deal := getDeal(2001); deal.IsPaused != 0 || !deal.Odds.Equal(base.Odds) {
		t.Fatalf("reopen changed original deal: %+v", deal)
	}
	if row := place(2001, base.Odds); row.Status != 1 {
		t.Fatalf("reopened market rejected bet: %+v", row)
	}
	if err := tx.Exec(`INSERT INTO game_odds_overrides (game_id, bet_no, odds, is_paused, updated_by)
		VALUES (2001, 201201, 2.5, 1, 'market-control-test')
		ON CONFLICT (game_id, bet_no) DO UPDATE SET odds = EXCLUDED.odds, is_paused = EXCLUDED.is_paused`).Error; err != nil {
		t.Fatal(err)
	}
	write(closeMarket, "test-key", http.StatusOK)
	write(`{"gameId":2001,"marketTypeIds":[2012],"isPaused":false}`, "test-key", http.StatusOK)
	if deal := getDeal(2001); deal.IsPaused != 1 || !deal.Odds.Equal(decimal.RequireFromString("2.5")) {
		t.Fatalf("market changes must preserve single-item override: %+v", deal)
	}
}

func TestAdminOddsEndpointRequiresTokenAndPersistsOverride(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewAdminOddsHandler(tx, catalog, "unit-admin-key").RegisterRoutes(router)

	payload := []byte(`{"gameId":2001,"betNo":201201,"odds":2.25,"isPaused":0,"actor":"unit-test"}`)
	req := httptest.NewRequest(http.MethodPost, "/api/admin/odds", bytes.NewReader(payload))
	req.Header.Set("Content-Type", "application/json")
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, req)
	if recorder.Code != http.StatusUnauthorized {
		t.Fatalf("missing token status=%d body=%s", recorder.Code, recorder.Body.String())
	}

	req = httptest.NewRequest(http.MethodPost, "/api/admin/odds", bytes.NewReader(payload))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Admin-Token", "unit-admin-key")
	recorder = httptest.NewRecorder()
	router.ServeHTTP(recorder, req)
	if recorder.Code != http.StatusOK {
		t.Fatalf("authorized status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	var row gameOddsOverride
	if err := tx.Where("game_id=2001 and bet_no=201201").First(&row).Error; err != nil {
		t.Fatalf("override not persisted: %v", err)
	}
	if !row.Odds.Equal(decimal.RequireFromString("2.25")) || row.UpdatedBy != "unit-test" {
		t.Fatalf("override row=%+v", row)
	}
}

func TestAdminOddsEndpointBatchPersistsAtomically(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewAdminOddsHandler(tx, catalog, "unit-admin-key").RegisterRoutes(router)

	payload := []byte(`{"actor":"agent-sim","items":[{"gameId":2001,"betNo":201201,"odds":2.31,"isPaused":0},{"gameId":2001,"betNo":201202,"odds":2.32,"isPaused":0}]}`)
	req := httptest.NewRequest(http.MethodPost, "/api/admin/odds", bytes.NewReader(payload))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Admin-Token", "unit-admin-key")
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, req)
	if recorder.Code != http.StatusOK {
		t.Fatalf("batch status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	for betNo, want := range map[int]string{201201: "2.31", 201202: "2.32"} {
		var row gameOddsOverride
		if err := tx.Where("game_id=2001 and bet_no=?", betNo).First(&row).Error; err != nil {
			t.Fatalf("batch override %d not persisted: %v", betNo, err)
		}
		if !row.Odds.Equal(decimal.RequireFromString(want)) || row.UpdatedBy != "agent-sim" {
			t.Fatalf("batch override %d row=%+v want odds %s actor agent-sim", betNo, row, want)
		}
	}

	badPayload := []byte(`{"actor":"agent-sim","items":[{"gameId":2001,"betNo":201201,"odds":2.99,"isPaused":0},{"gameId":2001,"betNo":999999,"odds":2.99,"isPaused":0}]}`)
	req = httptest.NewRequest(http.MethodPost, "/api/admin/odds", bytes.NewReader(badPayload))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Admin-Token", "unit-admin-key")
	recorder = httptest.NewRecorder()
	router.ServeHTTP(recorder, req)
	if recorder.Code != http.StatusBadRequest {
		t.Fatalf("bad batch status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	var row gameOddsOverride
	if err := tx.Where("game_id=2001 and bet_no=201201").First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if !row.Odds.Equal(decimal.RequireFromString("2.31")) {
		t.Fatalf("bad batch partially updated first row odds=%s want 2.31", row.Odds)
	}
}

// notReadyDrawProvider 对指定期号返回 OfficialNotReadyError，验证结算跳过不阻塞。
type notReadyDrawProvider struct {
	period   *draw.Period
	result   *draw.Result
	notReady map[string]bool
	calls    map[string]int
}

func (f *notReadyDrawProvider) CurrentPeriod(ctx context.Context, gameID int) (*draw.Period, error) {
	return f.period, nil
}

func (f *notReadyDrawProvider) Result(ctx context.Context, gameID int, periodNo string) (*draw.Result, error) {
	if f.calls != nil {
		f.calls[periodNo]++
	}
	if f.notReady[periodNo] {
		return nil, &draw.OfficialNotReadyError{PeriodNo: periodNo, Latest: "test-latest"}
	}
	if f.result == nil {
		return nil, draw.ErrPeriodNotDrawn
	}
	return f.result, nil
}

func TestSettleSkipsNotReadyPeriodWithoutBlockingOthers(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "1000")
	// A whole page waits for a missing result; the next bet must still settle.
	periodStuck := "20200101001"
	periodOK := "20200101002"
	numbers := []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}
	drawTS, _ := draw.PeriodDrawUnix(2001, periodOK)
	provider := &notReadyDrawProvider{
		period:   &draw.Period{GameID: 2001, PeriodNo: periodOK},
		result:   &draw.Result{GameID: 2001, PeriodNo: periodOK, Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
		notReady: map[string]bool{periodStuck: true},
		calls:    map[string]int{},
	}
	svc := newTestBetService(t, tx, provider)
	for i := 0; i <= 100; i++ {
		p := periodStuck
		if i == 100 {
			p = periodOK
		}
		bet := Bet{
			MemberID: memberID, SerialNo: int64(9000 + i), GameID: 2001, PeriodNo: p,
			BetNo: 201201, MarketTypeID: 2012, BetNoName: "冠军 大",
			Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("10"),
			UnitCount: 1, TotalMoney: decimal.RequireFromString("10"), WaterRate: decimal.RequireFromString("0"),
			HandicapID: 1, FinanceSnapshot: json.RawMessage(`{}`), BetStatus: 1, SettleStatus: 0,
		}
		if err := tx.Create(&bet).Error; err != nil {
			t.Fatalf("insert bet %s: %v", p, err)
		}
	}
	settlement := NewSettlementService(tx, provider, nil)
	settlement.now = svc.now
	settle := func(want int) {
		t.Helper()
		got, err := settlement.SettleDue(context.Background())
		if err != nil || got != want {
			t.Fatalf("settled=%d err=%v, want %d", got, err, want)
		}
	}
	settle(0)
	settle(1)
	if provider.calls[periodStuck] != 1 || provider.calls[periodOK] != 1 {
		t.Fatalf("one result lookup per period per batch: %v", provider.calls)
	}
	// 未出号那笔仍待结算
	var pending int64
	if err := tx.Model(&Bet{}).Where("period_no = ? AND settle_status = 0", periodStuck).Count(&pending).Error; err != nil {
		t.Fatalf("count pending: %v", err)
	}
	if pending != 100 {
		t.Fatalf("stuck period pending=%d, want 100", pending)
	}
	delete(provider.notReady, periodStuck)
	provider.result.PeriodNo = periodStuck
	settle(100)
	settle(0)
	var payouts int64
	if err := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = 'payout'", memberID).Count(&payouts).Error; err != nil || payouts != 101 {
		t.Fatalf("payout count=%d err=%v, want 101", payouts, err)
	}
}
