package draw

import (
	"context"
	"testing"
	"time"
)

func localSourceAt(ts time.Time) *LocalDrawSource {
	src := NewLocal()
	src.now = func() time.Time { return ts }
	return src
}

func TestCurrentPeriodOpenPhaseBoundaries(t *testing.T) {
	dayStart := time.Date(2026, 12, 9, 0, 0, 0, 0, time.Local)
	cases := []struct {
		gameID     int
		offsetSec  int
		periodNo   string
		prevPeriod string
	}{
		{2001, 69, "20261208480", "20261208479"},
		{2001, 70, "20261209001", "20261208480"},
		{2001, 71, "20261209001", "20261208480"},
		{2002, -16, "202612081152", "202612081151"},
		{2002, -15, "202612090001", "202612081152"},
		{2002, -14, "202612090001", "202612081152"},
		{2103, -46, "202612081152", "202612081151"},
		{2103, -45, "202612090001", "202612081152"},
	}
	for _, tc := range cases {
		src := localSourceAt(dayStart.Add(time.Duration(tc.offsetSec) * time.Second))
		period, err := src.CurrentPeriod(context.Background(), tc.gameID)
		if err != nil {
			t.Fatalf("game %d offset %d: %v", tc.gameID, tc.offsetSec, err)
		}
		if period.PeriodNo != tc.periodNo || period.PrevNo != tc.prevPeriod {
			t.Fatalf("game %d offset %d got %s(prev %s), want %s(prev %s)",
				tc.gameID, tc.offsetSec, period.PeriodNo, period.PrevNo, tc.periodNo, tc.prevPeriod)
		}
	}
}

func TestCurrentPeriodTimeFieldsAreConsistent(t *testing.T) {
	src := localSourceAt(time.Date(2026, 12, 9, 12, 34, 56, 0, time.Local))
	for _, gameID := range GameIDs() {
		period, err := src.CurrentPeriod(context.Background(), gameID)
		if err != nil {
			t.Fatalf("game %d: %v", gameID, err)
		}
		cfg := gameCfgs[gameID]
		if period.DrawTime-period.PeriodStart != int64(cfg.PeriodSeconds) {
			t.Fatalf("game %d draw-start=%d, want %d", gameID, period.DrawTime-period.PeriodStart, cfg.PeriodSeconds)
		}
		if period.DrawTime-period.CloseTime != int64(cfg.CloseBeforeDraw) {
			t.Fatalf("game %d draw-close=%d, want %d", gameID, period.DrawTime-period.CloseTime, cfg.CloseBeforeDraw)
		}
		if period.CloseCD < 0 || period.DrawCD < 0 || period.CloseCD > period.DrawCD {
			t.Fatalf("game %d invalid countdowns close=%d draw=%d", gameID, period.CloseCD, period.DrawCD)
		}
	}
}

func TestDrawScheduleUsesShanghaiIndependentOfServerTimezone(t *testing.T) {
	oldLocal := time.Local
	time.Local = time.UTC
	defer func() { time.Local = oldLocal }()

	// UTC 2026-01-01 16:05 是上海 2026-01-02 00:05；2001 第二期已开盘。
	period, err := localSourceAt(time.Date(2026, 1, 1, 16, 5, 0, 0, time.UTC)).CurrentPeriod(context.Background(), 2001)
	if err != nil {
		t.Fatal(err)
	}
	if period.PeriodNo != "20260102002" {
		t.Fatalf("PeriodNo=%s want Shanghai schedule 20260102002", period.PeriodNo)
	}
	got, err := PeriodDrawUnix(2001, "20260102001")
	if err != nil {
		t.Fatal(err)
	}
	want := time.Date(2026, 1, 1, 16, 4, 10, 0, time.UTC).Unix()
	if got != want {
		t.Fatalf("PeriodDrawUnix=%d want Shanghai instant %d", got, want)
	}
}

func TestPeriodDrawUnixAndValidation(t *testing.T) {
	dayStart := time.Date(2026, 12, 9, 0, 0, 0, 0, time.Local)
	got, err := PeriodDrawUnix(2001, "20261209001")
	if err != nil {
		t.Fatal(err)
	}
	want := dayStart.Unix() + 70 + 180
	if got != want {
		t.Fatalf("PeriodDrawUnix=%d, want %d", got, want)
	}

	invalid := []struct {
		gameID   int
		periodNo string
	}{
		{2001, "2026120901"},  // 少一位
		{2002, "20261209001"}, // 极速游戏需要 4 位序号
		{2001, "20261232001"}, // 非法日期
		{2001, "20261209000"}, // 序号从 1 开始
		{2001, "20261209481"}, // 超过每日期数
		{2999, "20261209001"}, // 未知游戏
	}
	for _, tc := range invalid {
		if err := validatePeriodNo(tc.gameID, tc.periodNo); err == nil {
			t.Fatalf("game %d period %s unexpectedly valid", tc.gameID, tc.periodNo)
		}
	}
}
