package store

import (
	"context"
	"fmt"
	"os"
	"testing"
	"time"

	"daxin-server/internal/bet"
	"daxin-server/internal/config"
	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func creditIntegrationDB(t *testing.T) *gorm.DB {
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

type creditDrawProvider struct {
	period *draw.Period
	result *draw.Result
}

func (p *creditDrawProvider) CurrentPeriod(context.Context, int) (*draw.Period, error) {
	return p.period, nil
}

func (p *creditDrawProvider) Result(context.Context, int, string) (*draw.Result, error) {
	return p.result, nil
}

func TestCreditResetDayUsesShanghaiDate(t *testing.T) {
	for _, tc := range []struct {
		at   time.Time
		want string
	}{
		{time.Date(2026, 1, 5, 15, 59, 0, 0, time.UTC), "2026-01-05"}, // 上海 23:59
		{time.Date(2026, 1, 5, 16, 0, 0, 0, time.UTC), "2026-01-06"},  // 上海次日 00:00
		{time.Date(2026, 1, 6, 0, 0, 0, 0, creditLocation), "2026-01-06"},
	} {
		if got := localDay(tc.at).Format("2006-01-02"); got != tc.want {
			t.Errorf("localDay(%s)=%s want %s", tc.at, got, tc.want)
		}
	}
}

func createCreditAccount(t *testing.T, tx *gorm.DB, moneyType int, balance, credit string) int64 {
	t.Helper()
	name := fmt.Sprintf("credit_test_%d", time.Now().UnixNano())
	var id int64
	err := tx.Raw(`INSERT INTO accounts (account,nickname,member_level,money_type,balance,credit)
		VALUES (?, ?, 11, ?, ?, ?) RETURNING member_id`, name, name, moneyType, balance, credit).Scan(&id).Error
	if err != nil {
		t.Fatalf("create account: %v", err)
	}
	return id
}

func TestCreditDailyResetInitializesThenResetsWithLedger(t *testing.T) {
	db := creditIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	creditID := createCreditAccount(t, tx, 1, "10", "100")
	cashID := createCreditAccount(t, tx, 2, "10", "100")
	resetter := NewCreditResetter(tx)
	clock := time.Date(2026, 1, 10, 23, 59, 0, 0, creditLocation)
	resetter.now = func() time.Time { return clock }

	count, err := resetter.ResetDue(context.Background())
	if err != nil {
		t.Fatalf("first reset scan: %v", err)
	}
	if count != 0 {
		t.Fatalf("first scan reset count=%d want 0 (NULL only initializes)", count)
	}
	var row creditAccountRow
	if err := tx.Where("member_id = ?", creditID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if !row.Balance.Equal(decimal.RequireFromString("10")) || row.CreditResetDay == nil {
		t.Fatalf("first scan row=%+v, want balance unchanged and day initialized", row)
	}

	clock = clock.Add(2 * time.Minute)
	count, err = resetter.ResetDue(context.Background())
	if err != nil {
		t.Fatalf("second reset scan: %v", err)
	}
	if count != 1 {
		t.Fatalf("second scan reset count=%d want 1", count)
	}
	row = creditAccountRow{}
	if err := tx.Where("member_id = ?", creditID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if !row.Balance.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("credit balance=%s want reset to credit 100", row.Balance)
	}
	if count, err := resetter.ResetDue(context.Background()); err != nil || count != 0 {
		t.Fatalf("same-day repeat count=%d err=%v", count, err)
	}
	var logs []creditBalanceLog
	if err := tx.Where("member_id IN ?", []int64{creditID, cashID}).Find(&logs).Error; err != nil {
		t.Fatal(err)
	}
	if len(logs) != 1 || logs[0].MemberID != creditID || logs[0].ChangeType != "credit_daily_reset" ||
		logs[0].Amount.String() != "90" || logs[0].BalanceAfter.String() != "100" ||
		logs[0].RefID != fmt.Sprintf("credit-reset-%d-20260111", creditID) {
		t.Fatalf("unexpected reset ledger: %+v", logs)
	}
	row = creditAccountRow{}
	if err := tx.Where("member_id = ?", cashID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	if !row.Balance.Equal(decimal.RequireFromString("10")) || row.CreditResetDay != nil {
		t.Fatalf("cash row=%+v, want untouched", row)
	}
	t.Log("fixed midnight: credit 10 -> 100 with one +90 ledger entry; cash 10 -> 10; same-day repeat 0")
}

func TestCreditResetReconcilesSettledBetLedgerIntegration(t *testing.T) {
	db := creditIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	settledMemberID := createCreditAccount(t, tx, 1, "100", "100")
	openMemberID := createCreditAccount(t, tx, 1, "100", "100")
	anchor := time.Date(2026, 1, 5, 0, 0, 0, 0, creditLocation)
	if err := tx.Exec(`UPDATE accounts SET credit_reset_day = ? WHERE member_id IN ?`, anchor, []int64{settledMemberID, openMemberID}).Error; err != nil {
		t.Fatal(err)
	}

	periodNo := "20200101001"
	drawTS, err := draw.PeriodDrawUnix(2001, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	provider := &creditDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawTS, 0)},
	}
	odds, err := bet.LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	betSvc := bet.NewService(tx, odds, provider)
	fixedNow := time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC)
	betSvc.SetClock(func() time.Time { return fixedNow })
	place := func(memberID int64) {
		t.Helper()
		outcome, err := betSvc.Place(context.Background(), memberID, bet.PlaceRequest{
			GameID: 2001, PeriodNo: periodNo,
			BetItems: []bet.PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
		})
		if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
			t.Fatalf("place member=%d outcome=%+v err=%v", memberID, outcome, err)
		}
	}
	settlement := bet.NewSettlementService(tx, provider, nil)

	place(settledMemberID)
	settled, err := settlement.SettleDue(context.Background())
	if err != nil || settled != 1 {
		t.Fatalf("pre-reset settled=%d err=%v want 1", settled, err)
	}
	place(openMemberID)

	balanceOf := func(memberID int64) creditAccountRow {
		t.Helper()
		var row creditAccountRow
		if err := tx.Where("member_id = ?", memberID).First(&row).Error; err != nil {
			t.Fatal(err)
		}
		return row
	}
	if row := balanceOf(settledMemberID); !row.Balance.Equal(decimal.RequireFromString("101.9827")) || !row.Credit.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("settled credit account row=%+v", row)
	}
	if row := balanceOf(openMemberID); !row.Balance.Equal(decimal.RequireFromString("98")) || !row.Credit.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("open credit account row=%+v", row)
	}

	resetter := NewCreditResetter(tx)
	resetter.now = func() time.Time { return time.Date(2026, 1, 6, 0, 1, 0, 0, creditLocation) }
	count, err := resetter.ResetDue(context.Background())
	if err != nil || count != 2 {
		t.Fatalf("reset count=%d err=%v want 2", count, err)
	}
	for _, memberID := range []int64{settledMemberID, openMemberID} {
		if row := balanceOf(memberID); !row.Balance.Equal(decimal.RequireFromString("100")) || !row.Credit.Equal(decimal.RequireFromString("100")) {
			t.Fatalf("post-reset member=%d row=%+v", memberID, row)
		}
	}

	settled, err = settlement.SettleDue(context.Background())
	if err != nil || settled != 1 {
		t.Fatalf("post-reset settled=%d err=%v want 1", settled, err)
	}
	if row := balanceOf(openMemberID); !row.Balance.Equal(decimal.RequireFromString("103.9827")) {
		t.Fatalf("post-reset settled open member row=%+v", row)
	}

	assertLedger := func(memberID int64, wantNet, wantFinal, wantReset string) {
		t.Helper()
		var logs []creditBalanceLog
		if err := tx.Where("member_id = ?", memberID).Order("id").Find(&logs).Error; err != nil {
			t.Fatal(err)
		}
		if len(logs) != 4 {
			t.Fatalf("member=%d ledger len=%d want 4（下注、派彩、退水、重置）: %+v", memberID, len(logs), logs)
		}
		counts := map[string]int{}
		ledgerNet := decimal.Zero
		running := decimal.RequireFromString("100")
		resetAmount := decimal.Zero
		for _, entry := range logs {
			counts[entry.ChangeType]++
			ledgerNet = ledgerNet.Add(entry.Amount)
			running = running.Add(entry.Amount)
			if !entry.BalanceAfter.Equal(running) {
				t.Fatalf("member=%d ledger running mismatch: %+v running=%s", memberID, entry, running)
			}
			if entry.ChangeType == "credit_daily_reset" {
				resetAmount = entry.Amount
			}
		}
		if counts["bet"] != 1 || counts["payout"] != 1 || counts["water"] != 1 || counts["credit_daily_reset"] != 1 ||
			!resetAmount.Equal(decimal.RequireFromString(wantReset)) ||
			!ledgerNet.Equal(decimal.RequireFromString(wantNet)) ||
			!running.Equal(decimal.RequireFromString(wantFinal)) {
			t.Fatalf("member=%d credit ledger mismatch: counts=%v net=%s running=%s reset=%s", memberID, counts, ledgerNet, running, resetAmount)
		}
	}
	assertLedger(settledMemberID, "0", "100", "-1.9827")
	assertLedger(openMemberID, "3.9827", "103.9827", "2")
}

func TestCreditDailyResetPreservesDirectChildAllocations(t *testing.T) {
	db := creditIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	suffix := time.Now().UnixNano()
	insert := func(account string, level int, parentID int64, parentLevel int, balance, credit string) int64 {
		t.Helper()
		var id int64
		err := tx.Raw(`INSERT INTO accounts (account,nickname,parent_id,parent_level,member_level,money_type,balance,credit)
			VALUES (?, ?, ?, ?, ?, 1, ?, ?) RETURNING member_id`, account, account, parentID, parentLevel, level, balance, credit).Scan(&id).Error
		if err != nil {
			t.Fatal(err)
		}
		return id
	}
	parentID := insert(fmt.Sprintf("crp%d", suffix), 3, 0, 0, "500", "500")
	childID := insert(fmt.Sprintf("crc%d", suffix), 4, parentID, 3, "120", "120")
	grandchildID := insert(fmt.Sprintf("crg%d", suffix), 11, childID, 4, "30", "30")
	anchor := time.Date(2026, 1, 5, 0, 0, 0, 0, creditLocation)
	if err := tx.Exec(`UPDATE accounts SET credit_reset_day = ? WHERE member_id IN ?`, anchor, []int64{parentID, childID, grandchildID}).Error; err != nil {
		t.Fatal(err)
	}
	resetter := NewCreditResetter(tx)
	resetter.now = func() time.Time { return time.Date(2026, 1, 6, 0, 1, 0, 0, creditLocation) }
	count, err := resetter.ResetDue(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if count != 3 {
		t.Fatalf("reset count=%d want 3（会员无差额也推进日期）", count)
	}
	balance := func(id int64) decimal.Decimal {
		t.Helper()
		var row creditAccountRow
		if err := tx.Where("member_id = ?", id).First(&row).Error; err != nil {
			t.Fatal(err)
		}
		return row.Balance
	}
	if got := balance(parentID); !got.Equal(decimal.RequireFromString("380")) {
		t.Fatalf("parent reset balance=%s want 500-120=380", got)
	}
	if got := balance(childID); !got.Equal(decimal.RequireFromString("90")) {
		t.Fatalf("child reset balance=%s want 120-30=90", got)
	}
	if got := balance(grandchildID); !got.Equal(decimal.RequireFromString("30")) {
		t.Fatalf("member reset balance=%s want 30", got)
	}
	var logs []creditBalanceLog
	if err := tx.Where("member_id IN ?", []int64{parentID, childID, grandchildID}).Order("member_id,id").Find(&logs).Error; err != nil {
		t.Fatal(err)
	}
	if len(logs) != 2 {
		t.Fatalf("allocation-aware reset ledger len=%d want 2: %+v", len(logs), logs)
	}
	amounts := map[int64]string{}
	for _, row := range logs {
		amounts[row.MemberID] = row.Amount.String()
	}
	if amounts[parentID] != "-120" || amounts[childID] != "-30" {
		t.Fatalf("allocation-aware reset ledger amounts=%v", amounts)
	}
}
