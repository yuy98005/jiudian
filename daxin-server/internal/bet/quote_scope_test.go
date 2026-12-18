package bet

import (
	"context"
	"testing"

	"daxin-server/internal/draw"
)

func TestPauseMissingRequiresSupportedMemberQuote(t *testing.T) {
	scope := quoteScope{handicapID: 2, goSource: func() bool { t.Fatal("unexpected policy lookup"); return false }}
	if scope.pauseMissing(2102, 100201, true) || scope.pauseMissing(2102, 999999, false) {
		t.Fatal("configured or unsupported item paused")
	}
	scope.goSource = nil
	if scope.pauseMissing(2102, 100201, false) {
		t.Fatal("anonymous quote paused")
	}
}

func TestMemberQuoteMissingConfig(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	svc := newTestBetService(t, tx, &fakeDrawProvider{period: &draw.Period{GameID: 2102, PeriodNo: "20260105001"}})
	ctx := context.Background()
	check := func(goSource, paused bool) {
		t.Helper()
		scope := quoteScope{handicapID: 2, goSource: func() bool { return goSource }}
		one, err := svc.quote(ctx, 2102, 100201, scope)
		if err != nil || one.Data == nil || one.Data.Acceptable == paused || (one.Data.IsPaused != 0) != paused {
			t.Fatalf("single: %+v err=%v", one, err)
		}
		all, err := svc.quotes(ctx, 2102, scope)
		if err != nil {
			t.Fatal(err)
		}
		for _, r := range all.Rows {
			if r.BetNo == 100201 {
				if r.IsPaused != one.Data.IsPaused || !r.Odds.Equal(one.Data.Odds) {
					t.Fatalf("batch %+v vs single %+v", r, one.Data)
				}
				return
			}
		}
		t.Fatal("missing quote row")
	}
	check(true, false)
	for _, stmt := range []string{
		"DELETE FROM odds_matrix WHERE game_id=2102 AND handicap_id=2 AND setting_market_id=11002",
		"DELETE FROM bet_item_setting_map WHERE game_id=2102 AND bet_no=100201",
	} {
		if err := tx.SavePoint("configured").Error; err != nil {
			t.Fatal(err)
		}
		if res := tx.Exec(stmt); res.Error != nil || res.RowsAffected != 1 {
			t.Fatalf("fixture: %v rows=%d", res.Error, res.RowsAffected)
		}
		check(true, true)
		check(false, false)
		if err := tx.RollbackTo("configured").Error; err != nil {
			t.Fatal(err)
		}
		check(true, false)
	}
}
