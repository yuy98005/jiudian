package monitor

import (
	"context"
	"testing"

	"daxin-server/internal/draw"
)

func TestMonitorClosedMergesManualClose(t *testing.T) {
	open := &draw.GameControl{GameID: 2001, IsOpen: true}
	closed := &draw.GameControl{GameID: 2001, IsOpen: false}
	for _, row := range []struct {
		name         string
		periodClosed bool
		control      *draw.GameControl
		want         bool
	}{
		{"时间开盘+人工开盘", false, open, false},
		{"时间开盘+人工关盘", false, closed, true},
		{"时间封盘+人工开盘", true, open, true},
		{"时间封盘+人工关盘", true, closed, true},
		{"无控制行视为开盘", false, nil, false},
	} {
		if got := monitorClosed(row.periodClosed, row.control); got != row.want {
			t.Errorf("%s: monitorClosed=%v want %v", row.name, got, row.want)
		}
	}
}

// stubMonitorPeriod 固定时间封盘状态，避免测试命中真实期号边界。
func stubMonitorPeriod(t *testing.T, periodClosed bool) {
	t.Helper()
	previous := monitorCurrentPeriod
	monitorCurrentPeriod = func(_ context.Context, gameID int) (*draw.Period, error) {
		return &draw.Period{
			GameID:   gameID,
			PeriodNo: "20261215001",
			PrevNo:   "20261214480",
			IsClosed: periodClosed,
			CloseCD:  30,
			DrawCD:   60,
		}, nil
	}
	t.Cleanup(func() { monitorCurrentPeriod = previous })
}

func TestMonitorPageReflectsManualGameCloseIntegration(t *testing.T) {
	tx := monitorDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	svc := NewService(tx)

	// 该游戏本测试不验证盘口停押与赔率覆盖，先清掉以免混入 IsPaused 判定。
	for _, stmt := range []string{
		`DELETE FROM game_market_controls WHERE game_id = 2001`,
		`DELETE FROM game_odds_overrides WHERE game_id = 2001`,
		`DELETE FROM game_controls WHERE game_id = 2001`,
	} {
		if err := tx.Exec(stmt).Error; err != nil {
			t.Fatal(err)
		}
	}
	setControl := func(open bool) {
		t.Helper()
		if err := tx.Exec(`INSERT INTO game_controls (game_id, is_open, updated_by, reason, updated_at)
			VALUES (2001, ?, 'monitor-page-test', 'manual close probe', now())
			ON CONFLICT (game_id) DO UPDATE SET is_open = EXCLUDED.is_open,
			updated_by = EXCLUDED.updated_by, reason = EXCLUDED.reason, updated_at = EXCLUDED.updated_at`,
			open).Error; err != nil {
			t.Fatal(err)
		}
	}
	requireState := func(scene string, wantClosed bool) {
		t.Helper()
		calls := map[string]func() (*PageData, error){
			"GetPageInit": func() (*PageData, error) {
				return svc.PageInit(ctx, Account{Level: 0}, true, 2001, nil)
			},
			"GetPageRefresh": func() (*PageData, error) {
				return svc.PageRefresh(ctx, Account{Level: 0}, true, 2001, nil, 1)
			},
		}
		for name, call := range calls {
			data, err := call()
			if err != nil {
				t.Fatalf("%s/%s: %v", scene, name, err)
			}
			if data.MainData.CurrentPeriod.IsClosed != wantClosed {
				t.Errorf("%s/%s: IsClosed=%v want %v", scene, name, data.MainData.CurrentPeriod.IsClosed, wantClosed)
			}
			if len(data.MainData.OddsData) == 0 {
				t.Fatalf("%s/%s: OddsData 为空，无法验证 IsPaused", scene, name)
			}
			for _, row := range data.MainData.OddsData {
				if row.IsPaused != wantClosed {
					t.Errorf("%s/%s: BetNo %d IsPaused=%v want %v",
						scene, name, row.BetNo, row.IsPaused, wantClosed)
				}
			}
		}
	}

	stubMonitorPeriod(t, false)
	setControl(false)
	requireState("人工关盘", true)

	setControl(true)
	requireState("人工开盘", false)

	if err := tx.Exec(`DELETE FROM game_controls WHERE game_id = 2001`).Error; err != nil {
		t.Fatal(err)
	}
	requireState("无控制行", false)

	stubMonitorPeriod(t, true)
	requireState("时间封盘", true)
}
