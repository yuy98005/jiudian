package store

import (
	"context"
	"fmt"
	"os"
	"testing"
	"time"

	"daxin-server/internal/config"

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
	clock := time.Date(2026, 1, 10, 23, 59, 0, 0, time.Local)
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
