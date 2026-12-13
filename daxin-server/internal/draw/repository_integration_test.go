package draw

import (
	"context"
	"os"
	"testing"
	"time"

	"daxin-server/internal/config"

	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func integrationDB(t *testing.T) *gorm.DB {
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

func integrationResult(codes string) *Result {
	drawTS, _ := PeriodDrawUnix(2001, "20200101001")
	return &Result{
		GameID:   2001,
		PeriodNo: "20200101001",
		Codes:    codes,
		Numbers:  parseCodes(codes),
		DrawTime: time.Unix(drawTS, 0),
		Source:   "local",
	}
}

func TestGormResultStoreNeverOverwritesFinalResult(t *testing.T) {
	db := integrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	repo := NewGormResultStore(tx)

	first := integrationResult("01,02,03,04,05,06,07,08,09,10")
	if err := repo.SaveResult(context.Background(), first); err != nil {
		t.Fatalf("save first: %v", err)
	}
	second := integrationResult("10,09,08,07,06,05,04,03,02,01")
	if err := repo.SaveResult(context.Background(), second); err != nil {
		t.Fatalf("save second: %v", err)
	}
	stored, err := repo.FindResult(context.Background(), 2001, "20200101001")
	if err != nil {
		t.Fatalf("find: %v", err)
	}
	if stored == nil || stored.Codes != first.Codes {
		t.Fatalf("stored=%+v, want immutable first codes %q", stored, first.Codes)
	}
}

func TestGormResultStoreCanFillPlaceholder(t *testing.T) {
	db := integrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	repo := NewGormResultStore(tx)
	if err := tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time, source)
		VALUES (2001, '20200101001', '', 0, now(), 'manual')`).Error; err != nil {
		t.Fatalf("insert placeholder: %v", err)
	}

	want := integrationResult("01,02,03,04,05,06,07,08,09,10")
	if err := repo.SaveResult(context.Background(), want); err != nil {
		t.Fatalf("save fill: %v", err)
	}
	stored, err := repo.FindResult(context.Background(), 2001, "20200101001")
	if err != nil {
		t.Fatalf("find: %v", err)
	}
	if stored == nil || stored.Codes != want.Codes || stored.Source != "local" {
		t.Fatalf("stored=%+v, want filled placeholder %+v", stored, want)
	}
}

func TestGormResultStoreIgnoresNonFinalRowWithCodes(t *testing.T) {
	// RIZ-1368 owner-fix-1 回归：status<>1 的行即使带非空号码也不算已定结果，
	// 读取视同缺失（与 SaveResult 红线互补），官方取号后允许补正为已定行。
	db := integrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	repo := NewGormResultStore(tx)
	if err := tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time, source)
		VALUES (2001, '20200101001', '04,05,06,07,08,09,10,01,02,03', 0, now(), 'manual')`).Error; err != nil {
		t.Fatalf("insert non-final row: %v", err)
	}
	stored, err := repo.FindResult(context.Background(), 2001, "20200101001")
	if err != nil {
		t.Fatalf("find: %v", err)
	}
	if stored != nil {
		t.Fatalf("non-final row treated as result: %+v", stored)
	}

	official := integrationResult("01,02,03,04,05,06,07,08,09,10")
	if err := repo.SaveResult(context.Background(), official); err != nil {
		t.Fatalf("save correction: %v", err)
	}
	stored, err = repo.FindResult(context.Background(), 2001, "20200101001")
	if err != nil || stored == nil || stored.Codes != official.Codes {
		t.Fatalf("stored=%+v err=%v, want corrected official codes", stored, err)
	}
}
