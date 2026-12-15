package bet

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"sort"
	"strings"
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

func createBetChainAccount(t *testing.T, tx *gorm.DB, level int, parentID int64, parentLevel int,
	balance, totalHold string) int64 {
	t.Helper()
	accountName := fmt.Sprintf("m3chain_%d_%d", level, time.Now().UnixNano())
	var memberID int64
	err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, parent_level, balance, total_hold_rate, handicap_id)
		VALUES (?, ?, ?, ?, ?, ?, ?, 1) RETURNING member_id`,
		accountName, accountName, level, parentID, parentLevel, balance, totalHold).Scan(&memberID).Error
	if err != nil {
		t.Fatalf("create chain account level %d: %v", level, err)
	}
	return memberID
}

func insertDirectCompanyShares(t *testing.T, tx *gorm.DB, rows ...Bet) {
	t.Helper()
	for _, row := range rows {
		shares, err := ComputeShares([]ShareNode{{
			MemberID: row.MemberID, Level: LevelMember, WaterRate: row.WaterRate, Odds: row.Odds,
		}}, false, companyTotalHoldDefault)
		if err != nil {
			t.Fatalf("direct shares bet %d: %v", row.ID, err)
		}
		for i := range shares {
			shares[i].BetID = row.ID
			if err := tx.Create(&shares[i]).Error; err != nil {
				t.Fatalf("insert direct share bet %d: %v", row.ID, err)
			}
		}
	}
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

func TestCatalogCoversSupportedBetShareConfig(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	var gameIDs []int
	if err := tx.Table("game_settings").Order("game_id").Pluck("game_id", &gameIDs).Error; err != nil {
		t.Fatal(err)
	}
	if len(gameIDs) == 0 {
		t.Fatal("game_settings is empty; catalog import did not run")
	}
	var missing []string
	for _, gameID := range gameIDs {
		gameType, ok := draw.GameType(gameID)
		if !ok {
			continue
		}
		for betNo := range catalog.byGameType[gameType] {
			if !IsSupportedBet(gameID, betNo) {
				continue
			}
			group, err := lookupSettingGroup(tx, gameID, betNo)
			if err != nil {
				t.Fatal(err)
			}
			if group == nil {
				missing = append(missing, fmt.Sprintf("game=%d bet=%d missing setting map", gameID, betNo))
				continue
			}
			for handicapID := 1; handicapID <= 9; handicapID++ {
				matrix, err := loadMatrixRow(tx, gameID, group.SettingMarketID, handicapID)
				if err != nil {
					t.Fatal(err)
				}
				if matrix == nil {
					missing = append(missing, fmt.Sprintf("game=%d bet=%d group=%d missing matrix handicap=%d", gameID, betNo, group.SettingMarketID, handicapID))
				}
			}
		}
	}
	if len(missing) > 0 {
		sort.Strings(missing)
		if len(missing) > 20 {
			missing = append(missing[:20], fmt.Sprintf("... and %d more", len(missing)-20))
		}
		t.Fatalf("supported bets lack share config:\n%s", strings.Join(missing, "\n"))
	}
}

func TestPlaceRejectsWhenShareConfigMissing(t *testing.T) {
	for _, tc := range []struct{ name, remove, want string }{
		{"matrix", `DELETE FROM odds_matrix WHERE game_id = 2001 AND setting_market_id = 21002 AND handicap_id = 1`, "odds_matrix"},
		{"map", `DELETE FROM bet_item_setting_map WHERE game_id = 2001 AND bet_no = 201201`, "bet_item_setting_map"},
	} {
		t.Run(tc.name, func(t *testing.T) { testPlaceRejectsMissingConfig(t, tc.remove, tc.want) })
	}
}

func testPlaceRejectsMissingConfig(t *testing.T, remove, want string) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "100")
	if result := tx.Exec(remove); result.Error != nil || result.RowsAffected != 1 {
		t.Fatalf("remove config: %+v", result)
	}
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{
			{BetNo: 201101, Odds: decimal.RequireFromString("9.9135"), BetMoney: decimal.RequireFromString("2")},
			{BetNo: 201201, Odds: decimal.RequireFromString("1.5"), BetMoney: decimal.RequireFromString("2")},
		},
	})
	if err == nil || !strings.Contains(err.Error(), want) {
		t.Errorf("missing config must take precedence over fallback odds: outcome=%+v err=%v", outcome, err)
	}
	var betCount, logCount int64
	if err := tx.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Model(&balanceLog{}).Where("member_id = ?", memberID).Count(&logCount).Error; err != nil {
		t.Fatal(err)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if betCount != 0 || logCount != 0 || !account.Balance.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("missing config changed money state: bets=%d logs=%d balance=%s", betCount, logCount, account.Balance)
	}
	var exposure int64
	if err := tx.Table("item_exposure").Where("member_id = ?", memberID).Count(&exposure).Error; err != nil || exposure != 0 {
		t.Fatalf("missing config committed exposure: %d, %v", exposure, err)
	}
}

func TestPlaceRejectsPausedOrDisabledAccountChain(t *testing.T) {
	cases := []struct {
		name             string
		memberPaused     bool
		ancestorPaused   bool
		ancestorDisabled bool
		want             string
	}{
		{name: "member paused", memberPaused: true, want: "用户当前账号已被停押"},
		{name: "ancestor paused", ancestorPaused: true, want: "用户当前账号已被停押"},
		{name: "ancestor disabled", ancestorDisabled: true, want: "账号已停用或锁定"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			db := betIntegrationDB(t)
			tx := db.Begin()
			defer tx.Rollback()
			lv1ID := createBetChainAccount(t, tx, 2, 0, 0, "100", "95")
			parentID := createBetChainAccount(t, tx, 10, lv1ID, 2, "100", "90")
			memberID := createBetChainAccount(t, tx, 11, parentID, 10, "100", "0")
			if tc.memberPaused {
				if err := tx.Exec(`UPDATE accounts SET is_paused = true WHERE member_id = ?`, memberID).Error; err != nil {
					t.Fatal(err)
				}
			}
			if tc.ancestorPaused {
				if err := tx.Exec(`UPDATE accounts SET is_paused = true WHERE member_id = ?`, parentID).Error; err != nil {
					t.Fatal(err)
				}
			}
			if tc.ancestorDisabled {
				if err := tx.Exec(`UPDATE accounts SET is_disabled = true WHERE member_id = ?`, parentID).Error; err != nil {
					t.Fatal(err)
				}
			}
			periodNo := "20200101001"
			provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
			svc := newTestBetService(t, tx, provider)
			req := PlaceRequest{
				GameID: 2001, PeriodNo: periodNo,
				BetItems: []PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
			}
			outcome, err := svc.Place(context.Background(), memberID, req)
			if err != nil {
				t.Fatalf("place error: %v", err)
			}
			if outcome == nil || outcome.Status != 2 || outcome.Message != tc.want {
				t.Fatalf("outcome=%+v want status=2 message=%q", outcome, tc.want)
			}
			assertDoBetRejection(t, svc, memberID, req, tc.want)
			var betCount, logCount int64
			if err := tx.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount).Error; err != nil {
				t.Fatal(err)
			}
			if err := tx.Model(&balanceLog{}).Where("member_id = ?", memberID).Count(&logCount).Error; err != nil {
				t.Fatal(err)
			}
			var account accountMoneyRow
			if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
				t.Fatal(err)
			}
			if betCount != 0 || logCount != 0 || !account.Balance.Equal(decimal.RequireFromString("100")) {
				t.Fatalf("blocked chain changed money state: bets=%d logs=%d balance=%s", betCount, logCount, account.Balance)
			}
		})
	}
}

func TestPlaceD32LossGateDoesNotStopGame(t *testing.T) {
	for _, tc := range []struct {
		name    string
		limited string
		want    string
	}{
		{name: "member reached limit", limited: "member", want: "用户当前账号已达亏损限额"},
		{name: "parent reached limit", limited: "parent", want: "上级账号已达亏损限额"},
		{name: "higher ancestor reached limit", limited: "top", want: "上级账号已达亏损限额"},
		{name: "configured limit without reached status"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			tx := betIntegrationDB(t).Begin()
			defer tx.Rollback()
			top := createBetChainAccount(t, tx, 2, 0, 0, "100", "95")
			parent := createBetChainAccount(t, tx, 10, top, 2, "100", "90")
			member := createBetChainAccount(t, tx, 11, parent, 10, "100", "0")
			other := createBetTestAccount(t, tx, "100")
			if err := tx.Exec(`UPDATE accounts SET max_lost_money = 50 WHERE member_id IN ?`, []int64{top, parent, member}).Error; err != nil {
				t.Fatal(err)
			}
			if tc.limited != "" {
				target := map[string]int64{"member": member, "parent": parent, "top": top}[tc.limited]
				if err := tx.Exec(`UPDATE accounts SET is_loss_limited = true WHERE member_id = ?`, target).Error; err != nil {
					t.Fatal(err)
				}
			}
			const periodNo = "20200101001"
			svc := newTestBetService(t, tx, &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}})
			req := PlaceRequest{GameID: 2001, PeriodNo: periodNo, BetItems: []PlaceItem{
				{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.NewFromInt(2)},
				{BetNo: 201202, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.NewFromInt(2)},
			}}
			outcome, err := svc.Place(context.Background(), member, req)
			if tc.want == "" {
				if err != nil || outcome == nil || outcome.Status != 1 || outcome.Data == nil {
					t.Fatalf("configuration alone blocked a bet: outcome=%+v err=%v", outcome, err)
				}
				if items := outcome.Data.BetItems; len(items) != 2 || items[0].BetID == 0 || items[1].BetID == 0 {
					t.Fatalf("configured but untriggered member did not place both bets: %+v", items)
				}
				return
			}
			if err != nil || outcome == nil || outcome.Status != 2 || outcome.Message != tc.want || outcome.Data != nil {
				t.Errorf("outcome=%+v err=%v, want status=2 message=%q no data", outcome, err, tc.want)
			}
			assertDoBetRejection(t, svc, member, req, tc.want)
			var got struct {
				Balance      decimal.Decimal
				Bets         int
				Logs         int
				Exposure     int
				AccountPause int
				GameOpen     bool
				MarketPause  int
			}
			if err := tx.Raw(`SELECT
				(SELECT balance FROM accounts WHERE member_id = ?) AS balance,
				(SELECT count(*) FROM bets WHERE member_id = ?) AS bets,
				(SELECT count(*) FROM balance_logs WHERE member_id = ?) AS logs,
				(SELECT count(*) FROM item_exposure WHERE member_id IN ?) AS exposure,
				(SELECT count(*) FROM accounts WHERE member_id IN ? AND is_paused) AS account_pause,
				(SELECT is_open FROM game_controls WHERE game_id = 2001) AS game_open,
				(SELECT count(*) FROM game_market_controls WHERE game_id = 2001) AS market_pause`,
				member, member, member, []int64{top, parent, member}, []int64{top, parent, member}).Scan(&got).Error; err != nil {
				t.Fatal(err)
			}
			if !got.Balance.Equal(decimal.NewFromInt(100)) || got.Bets != 0 || got.Logs != 0 || got.Exposure != 0 ||
				got.AccountPause != 0 || !got.GameOpen || got.MarketPause != 0 {
				t.Errorf("loss gate changed money or stop-bet state: %+v", got)
			}
			req.BetItems = req.BetItems[:1]
			outcome, err = svc.Place(context.Background(), other, req)
			if err != nil || outcome == nil || outcome.Status != 1 || outcome.Data == nil {
				t.Fatalf("unrelated member blocked in same game/period: outcome=%+v err=%v", outcome, err)
			}
			if items := outcome.Data.BetItems; len(items) != 1 || items[0].BetID == 0 {
				t.Fatalf("unrelated member did not place a bet: %+v", items)
			}
		})
	}
}

func TestPlaceAllowsLockedAncestor(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	lv1ID := createBetChainAccount(t, tx, 2, 0, 0, "100", "95")
	parentID := createBetChainAccount(t, tx, 10, lv1ID, 2, "100", "90")
	memberID := createBetChainAccount(t, tx, 11, parentID, 10, "100", "0")
	if err := tx.Exec(`UPDATE accounts SET is_locked = true WHERE member_id = ?`, parentID).Error; err != nil {
		t.Fatal(err)
	}
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil || outcome == nil || outcome.Status != 1 || outcome.Data == nil {
		t.Fatalf("locked ancestor blocked bet: outcome=%+v err=%v", outcome, err)
	}
	var betCount, logCount int64
	if err := tx.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = 'bet'", memberID).Count(&logCount).Error; err != nil {
		t.Fatal(err)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if betCount != 1 || logCount != 1 || !account.Balance.Equal(decimal.RequireFromString("98")) {
		t.Fatalf("locked ancestor changed money incorrectly: bets=%d logs=%d balance=%s", betCount, logCount, account.Balance)
	}
}

func TestPlaceEnforcesItemLimitAcrossDuplicateItemsInOneRequest(t *testing.T) {
	for _, tc := range []struct {
		name     string
		limit    int
		existing bool
		reject   bool
	}{
		{name: "new batch over cap", limit: 3, reject: true},
		{name: "existing exposure plus batch over cap", limit: 4, existing: true, reject: true},
		{name: "batch exactly at cap", limit: 4},
	} {
		t.Run(tc.name, func(t *testing.T) {
			testBatchItemLimit(t, tc.limit, tc.existing, tc.reject)
		})
	}
}

func testBatchItemLimit(t *testing.T, limit int, existing, reject bool) {
	t.Helper()
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	lv1ID := createBetChainAccount(t, tx, 2, 0, 0, "100", "95")
	parentID := createBetChainAccount(t, tx, 10, lv1ID, 2, "100", "90")
	memberID := createBetChainAccount(t, tx, 11, parentID, 10, "100", "0")
	if err := tx.Exec(`INSERT INTO account_bet_limit
		(member_id, game_id, setting_market_id, one_bet_min, one_bet_max, one_item_max)
		VALUES (?, 2001, 21002, 0, 0, ?)`, memberID, limit).Error; err != nil {
		t.Fatal(err)
	}
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	item := PlaceItem{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}
	other := item
	other.BetNo = 201202
	wantCount, wantExposure := int64(0), int64(0)
	if existing {
		out, err := svc.Place(context.Background(), memberID, PlaceRequest{
			GameID: 2001, PeriodNo: periodNo, BetItems: []PlaceItem{item},
		})
		if err != nil || out == nil || out.Data == nil || out.Data.BetItems[0].BetID == 0 {
			t.Fatalf("seed exposure: outcome=%+v err=%v", out, err)
		}
		wantCount, wantExposure = 1, 2
	}
	req := PlaceRequest{
		GameID: 2001, PeriodNo: periodNo, BetItems: []PlaceItem{other, item, item},
	}
	outcome, err := svc.Place(context.Background(), memberID, req)
	if err != nil || outcome == nil {
		t.Fatalf("place outcome=%+v err=%v", outcome, err)
	}
	wantOtherExposure := decimal.Zero
	if reject {
		if outcome.Status != 2 || outcome.Data != nil || outcome.Message != "超过单项最高限额" {
			t.Errorf("expected whole-batch item-limit rejection: %+v", outcome)
		}
		assertDoBetRejection(t, svc, memberID, req, "超过单项最高限额")
	} else {
		if outcome.Status != 1 || outcome.Data == nil || len(outcome.Data.BetItems) != 3 {
			t.Fatalf("expected three accepted items at cap: %+v", outcome)
		}
		wantCount, wantExposure = 3, 4
		wantOtherExposure = decimal.NewFromInt(2)
	}
	var betCount, logCount int64
	if err := tx.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = 'bet'", memberID).Count(&logCount).Error; err != nil {
		t.Fatal(err)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if betCount != wantCount || logCount != wantCount || !account.Balance.Equal(decimal.NewFromInt(100-2*wantCount)) {
		t.Fatalf("duplicate item limit state: bets=%d logs=%d balance=%s", betCount, logCount, account.Balance)
	}
	for _, check := range []struct {
		betNo int
		want  decimal.Decimal
	}{{item.BetNo, decimal.NewFromInt(wantExposure)}, {other.BetNo, wantOtherExposure}} {
		got, err := currentExposure(tx, 2001, periodNo, check.betNo, memberID)
		if err != nil || !got.Equal(check.want) {
			t.Fatalf("item %d exposure=%s want=%s err=%v", check.betNo, got, check.want, err)
		}
	}
}

func assertDoBetRejection(t *testing.T, svc *Service, memberID int64, req PlaceRequest, reason string) {
	t.Helper()
	router := gin.New()
	NewHandler(svc, followTestAuth{"fixture": memberID}).RegisterRoutes(router)
	body, err := json.Marshal(req)
	if err != nil {
		t.Fatal(err)
	}
	form := url.Values{"betParams": {string(body)}}
	request := httptest.NewRequest(http.MethodPost, "/Bet/DoBet", strings.NewReader(form.Encode()))
	request.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	request.Header.Set("Authorization", "Bearer fixture")
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, request)
	var got struct {
		Status int
		Data   string
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil ||
		rec.Code != http.StatusOK || got.Status != 2 || got.Data != reason {
		t.Errorf("DoBet: HTTP %d body=%s, want Status=2 Data=%q (decode: %v)", rec.Code, rec.Body, reason, err)
	}
}

func TestSettlementRejectsBetWithoutShares(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "100")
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
		BetItems: []PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("place outcome=%+v err=%v", outcome, err)
	}
	betID := outcome.Data.BetItems[0].BetID
	var shares []BetShare
	if err := tx.Where("bet_id = ?", betID).Find(&shares).Error; err != nil || len(shares) == 0 {
		t.Fatalf("read original fixture shares: %v, count=%d", err, len(shares))
	}
	if err := tx.Exec(`DELETE FROM bet_shares WHERE bet_id = ?`, betID).Error; err != nil {
		t.Fatal(err)
	}
	outcome, err = svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("second place outcome=%+v err=%v", outcome, err)
	}
	siblingID := outcome.Data.BetItems[0].BetID
	settlement := NewSettlementService(tx, provider, nil)
	settlement.now = svc.now
	settled, err := settlement.SettleDue(context.Background())
	if err != nil || settled != 1 {
		t.Fatalf("missing snapshot blocked later valid settlement: settled=%d err=%v", settled, err)
	}
	var row Bet
	if err := tx.Where("id = ?", betID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	var payoutLogs, waterLogs int64
	if err := tx.Model(&balanceLog{}).Where("ref_id = ? AND change_type = 'payout'", fmt.Sprint(betID)).Count(&payoutLogs).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Model(&balanceLog{}).Where("ref_id = ? AND change_type = 'water'", fmt.Sprint(betID)).Count(&waterLogs).Error; err != nil {
		t.Fatal(err)
	}
	if row.SettleStatus != 0 || payoutLogs != 0 || waterLogs != 0 {
		t.Fatalf("missing-share bet changed settlement state: row=%+v payoutLogs=%d waterLogs=%d", row, payoutLogs, waterLogs)
	}
	var shareResults int64
	if err := tx.Model(&BetShareResult{}).Where("bet_id = ?", betID).Count(&shareResults).Error; err != nil || shareResults != 0 {
		t.Fatalf("missing snapshot generated share results: %d, %v", shareResults, err)
	}
	var sibling Bet
	if err := tx.First(&sibling, siblingID).Error; err != nil || sibling.SettleStatus != 1 {
		t.Fatalf("sibling did not settle: status=%d err=%v", sibling.SettleStatus, err)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	wantBalance := decimal.NewFromInt(96).Add(sibling.ResultMoney).Add(sibling.WaterMoney)
	if !account.Balance.Equal(wantBalance) {
		t.Fatalf("balance=%s want=%s (only sibling payout and water)", account.Balance, wantBalance)
	}
	// Restore only the original synthetic snapshot to prove the pending row is retried.
	if err := tx.Create(&shares).Error; err != nil {
		t.Fatal(err)
	}
	if n, err := settlement.SettleDue(context.Background()); err != nil || n != 1 {
		t.Fatalf("retry after fixture restoration: settled=%d err=%v", n, err)
	}
	if n, err := settlement.SettleDue(context.Background()); err != nil || n != 0 {
		t.Fatalf("settled row was retried: settled=%d err=%v", n, err)
	}
}

func TestSettlementReconcilesSharesResultsAndLedgerIntegration(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()

	lv1ID := createBetChainAccount(t, tx, 2, 0, 1, "200", "90")
	agentID := createBetChainAccount(t, tx, 3, lv1ID, 2, "80", "50")
	memberID := createBetChainAccount(t, tx, 11, agentID, 3, "100", "0")
	effective := time.Date(2020, 1, 1, 0, 0, 0, 0, time.UTC)
	for _, row := range [][3]any{
		{memberID, 2001, "50"}, // 二级代理在会员线上占 50
		{agentID, 2001, "20"},  // 一级代理在二级线上占 20，剩余占余归一级
	} {
		if err := tx.Exec(`INSERT INTO account_parent_hold (child_member_id,game_id,parent_hold_rate,effective_from)
			VALUES (?,?,?,?)`, row[0], row[1], row[2], effective).Error; err != nil {
			t.Fatal(err)
		}
	}
	for _, row := range [][2]any{
		{memberID, "3"},
		{agentID, "3.865"},
		{lv1ID, "3.865"},
	} {
		if err := tx.Exec(`INSERT INTO account_water (member_id,game_id,setting_market_id,handicap_id,water_rate)
			VALUES (?,2001,21002,1,?)`, row[0], row[1]).Error; err != nil {
			t.Fatal(err)
		}
	}

	periodNo := "20200101001"
	numbers := []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10} // 冠军 6：大胜、小输
	drawTS, _ := draw.PeriodDrawUnix(2001, periodNo)
	provider := &fakeDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
	}
	svc := newTestBetService(t, tx, provider)
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{
			{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")},
			{BetNo: 201202, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("3")},
		},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 2 {
		t.Fatalf("place outcome=%+v err=%v", outcome, err)
	}
	for _, item := range outcome.Data.BetItems {
		if item.Status != 1 {
			t.Fatalf("bet rejected: %+v", item)
		}
	}

	settlement := NewSettlementService(tx, provider, nil)
	settlement.now = svc.now
	settled, err := settlement.SettleDue(context.Background())
	if err != nil || settled != 2 {
		t.Fatalf("settle count=%d err=%v, want 2", settled, err)
	}

	var bets []Bet
	if err := tx.Where("member_id = ?", memberID).Order("id").Find(&bets).Error; err != nil || len(bets) != 2 {
		t.Fatalf("bets len=%d err=%v", len(bets), err)
	}
	expectedMoney := map[int][4]string{
		201201: {"3.9654", "1.9654", "0.06", "2.0254"}, // 派彩、净赢、退水、净赢+退水
		201202: {"0", "-3", "0.09", "-2.91"},           // 输注无派彩，但退水仍入账
	}
	wantAgentCommission := map[int]string{201201: "0.00865", 201202: "0.012975"}
	wantAgentWater := map[int]string{201201: "-0.02135", 201202: "-0.032025"}
	wantHolds := map[int]string{0: "5", 1: "5", 2: "40", 3: "50"}
	wantUpper := map[int]string{0: "0", 1: "5", 2: "10", 3: "50"}
	for _, row := range bets {
		exp := expectedMoney[row.BetNo]
		if !row.ResultMoney.Equal(decimal.RequireFromString(exp[0])) ||
			!row.ProfitMoney.Equal(decimal.RequireFromString(exp[1])) ||
			!row.WaterMoney.Equal(decimal.RequireFromString(exp[2])) ||
			!row.NetProfitMoney.Equal(decimal.RequireFromString(exp[3])) {
			t.Fatalf("bet %d money mismatch: %+v", row.BetNo, row)
		}

		var shares []BetShare
		if err := tx.Where("bet_id = ?", row.ID).Order("level").Find(&shares).Error; err != nil {
			t.Fatal(err)
		}
		if len(shares) != 4 {
			t.Fatalf("bet %d shares len=%d want 4", row.ID, len(shares))
		}
		holdSum := decimal.Zero
		for _, share := range shares {
			holdSum = holdSum.Add(share.HoldRate)
			if !share.HoldRate.Equal(decimal.RequireFromString(wantHolds[share.Level])) ||
				!share.UpperHoldSum.Equal(decimal.RequireFromString(wantUpper[share.Level])) {
				t.Fatalf("bet %d share mismatch: %+v", row.ID, share)
			}
			if share.Level == 2 && share.MemberID != lv1ID || share.Level == 3 && share.MemberID != agentID {
				t.Fatalf("bet %d share owner mismatch: %+v", row.ID, share)
			}
		}
		if !holdSum.Equal(decimal.NewFromInt(100)) {
			t.Fatalf("bet %d hold sum=%s want 100", row.ID, holdSum)
		}

		var results []BetShareResult
		if err := tx.Where("bet_id = ?", row.ID).Order("level").Find(&results).Error; err != nil {
			t.Fatal(err)
		}
		if len(results) != len(shares) {
			t.Fatalf("bet %d results len=%d want %d", row.ID, len(results), len(shares))
		}
		sumResult, sumWater := decimal.Zero, decimal.Zero
		rowTolerance := decimal.RequireFromString("0.000001")
		for _, result := range results {
			sumResult = sumResult.Add(result.ResultMoney)
			sumWater = sumWater.Add(result.WaterMoney)
			profitDiff := result.Profit.Sub(result.ResultMoney.Add(result.WaterMoney)).Abs()
			totalDiff := result.TotalProfit.Sub(result.Profit.Add(result.OddsDiff)).Abs()
			if profitDiff.GreaterThan(rowTolerance) || totalDiff.GreaterThan(rowTolerance) {
				t.Fatalf("bet %d result identity mismatch beyond numeric(18,6) rounding: %+v", row.ID, result)
			}
			if result.Level == 3 {
				commissionDiff := result.CommissionDiff.Sub(decimal.RequireFromString(wantAgentCommission[row.BetNo])).Abs()
				agentWaterDiff := result.WaterMoney.Sub(decimal.RequireFromString(wantAgentWater[row.BetNo])).Abs()
				if commissionDiff.GreaterThan(rowTolerance) || agentWaterDiff.GreaterThan(rowTolerance) {
					t.Fatalf("bet %d agent water/commission mismatch: %+v", row.ID, result)
				}
			}
		}
		sumTolerance := rowTolerance.Mul(decimal.NewFromInt(int64(len(results))))
		if sumResult.Add(row.ProfitMoney).Abs().GreaterThan(sumTolerance) ||
			sumWater.Add(row.WaterMoney).Abs().GreaterThan(sumTolerance) {
			t.Fatalf("bet %d share sums result=%s/%s water=%s/%s", row.ID,
				sumResult, row.ProfitMoney.Neg(), sumWater, row.WaterMoney.Neg())
		}
	}

	var logs []balanceLog
	if err := tx.Where("member_id = ?", memberID).Order("id").Find(&logs).Error; err != nil {
		t.Fatal(err)
	}
	if len(logs) != 5 {
		t.Fatalf("ledger len=%d want 5（2 下注、1 派彩、2 退水）: %+v", len(logs), logs)
	}
	counts := map[string]int{}
	ledgerNet := decimal.Zero
	running := decimal.RequireFromString("100")
	for _, logRow := range logs {
		counts[logRow.ChangeType]++
		ledgerNet = ledgerNet.Add(logRow.Amount)
		running = running.Add(logRow.Amount)
		if !logRow.BalanceAfter.Equal(running) {
			t.Fatalf("ledger running balance mismatch: %+v running=%s", logRow, running)
		}
	}
	if counts["bet"] != 2 || counts["payout"] != 1 || counts["water"] != 2 {
		t.Fatalf("ledger type counts=%v", counts)
	}
	betNet := decimal.Zero
	for _, row := range bets {
		betNet = betNet.Add(row.ProfitMoney).Add(row.WaterMoney)
	}
	if !ledgerNet.Equal(betNet) || !running.Equal(decimal.RequireFromString("99.1154")) {
		t.Fatalf("ledger net=%s bet net=%s final=%s", ledgerNet, betNet, running)
	}
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(running) {
		t.Fatalf("account balance=%s want ledger final %s", account.Balance, running)
	}

	gin.SetMode(gin.TestMode)
	ledgerRouter := gin.New()
	NewMemberLedgerHandler(tx, "ledger-token").RegisterRoutes(ledgerRouter)
	ledgerReq := httptest.NewRequest(http.MethodGet, "/api/internal/member/ledger/detail?account="+account.Account+
		"&date=2026-01-05&settle_status=1", nil)
	ledgerReq.Header.Set("X-Admin-Token", "ledger-token")
	ledgerRec := httptest.NewRecorder()
	ledgerRouter.ServeHTTP(ledgerRec, ledgerReq)
	if ledgerRec.Code != http.StatusOK {
		t.Fatalf("member ledger status=%d body=%s", ledgerRec.Code, ledgerRec.Body.String())
	}
	var ledgerPayload struct {
		Status int `json:"Status"`
		Data   struct {
			RecordCount int              `json:"RecordCount"`
			DataList    []map[string]any `json:"DataList"`
		} `json:"Data"`
	}
	if err := json.Unmarshal(ledgerRec.Body.Bytes(), &ledgerPayload); err != nil {
		t.Fatal(err)
	}
	if ledgerPayload.Status != 1 || ledgerPayload.Data.RecordCount != 2 || len(ledgerPayload.Data.DataList) != 4 {
		t.Fatalf("member ledger payload=%+v", ledgerPayload)
	}
	first, total := ledgerPayload.Data.DataList[0], ledgerPayload.Data.DataList[len(ledgerPayload.Data.DataList)-1]
	if first["MemberProfitMoney"].(float64) != 2.0254 || first["MemberResultMoney"].(float64) != 1.9654 ||
		first["MemberWaterMoney"].(float64) != 0.06 || first["MemberWaterRate"].(float64) != 0.03 {
		t.Fatalf("member ledger first row=%+v", first)
	}
	if total["BetMoney"].(float64) != 5 || total["MemberProfitMoney"].(float64) != -0.8846 ||
		total["MemberResultMoney"].(float64) != -1.0346 || total["MemberWaterMoney"].(float64) != 0.15 {
		t.Fatalf("member ledger total row=%+v", total)
	}

	for _, row := range []struct {
		memberID int64
		want     string
	}{
		{agentID, "80"},
		{lv1ID, "200"},
	} {
		var agent accountMoneyRow
		if err := tx.Where("member_id = ?", row.memberID).First(&agent).Error; err != nil {
			t.Fatal(err)
		}
		if !agent.Balance.Equal(decimal.RequireFromString(row.want)) {
			t.Fatalf("agent %d balance=%s want unchanged %s", row.memberID, agent.Balance, row.want)
		}
	}

	again, err := settlement.SettleDue(context.Background())
	if err != nil || again != 0 {
		t.Fatalf("second settle count=%d err=%v", again, err)
	}
	var resultCount int64
	if err := tx.Model(&BetShareResult{}).Where("bet_id IN ?", []uint64{bets[0].ID, bets[1].ID}).Count(&resultCount).Error; err != nil {
		t.Fatal(err)
	}
	if resultCount != 8 {
		t.Fatalf("share result rows after second settle=%d want 8", resultCount)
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
		insertDirectCompanyShares(t, tx, bet)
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
