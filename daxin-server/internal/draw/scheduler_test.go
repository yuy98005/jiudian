package draw

import (
	"bytes"
	"context"
	"log"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

type delayedDrawSource struct {
	*LocalDrawSource
	missing string
}

func (s *delayedDrawSource) FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	if gameID == 2001 && periodNo == s.missing {
		return nil, &OfficialNotReadyError{PeriodNo: periodNo, Latest: "fixture"}
	}
	return s.LocalDrawSource.FetchResult(ctx, gameID, periodNo)
}

func TestSchedulerRecoversMissingDrawWithoutBets(t *testing.T) {
	const missing, next = "20261209001", "20261209002"
	drawTS, err := PeriodDrawUnix(2001, missing)
	if err != nil {
		t.Fatal(err)
	}
	nextTS, err := PeriodDrawUnix(2001, next)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Unix(drawTS, 0)
	local := NewLocal()
	local.now = func() time.Time { return now }
	source := &delayedDrawSource{LocalDrawSource: local, missing: missing}
	store := newMemoryResultStore()
	service := NewService(source, store)
	service.now = local.now
	scheduler := NewScheduler(service, nil, time.Second)
	var logs bytes.Buffer
	original := log.Writer()
	log.SetOutput(&logs)
	t.Cleanup(func() { log.SetOutput(original) })
	ctx := context.Background()

	scheduler.Tick(ctx)
	if strings.Contains(logs.String(), "draw_missing game_id=2001 period_no="+missing) {
		t.Fatal("first failure alerted before the grace period")
	}
	now = now.Add(45 * time.Second)
	scheduler.Tick(ctx)
	now = now.Add(45 * time.Second)
	scheduler.Tick(ctx)
	now = time.Unix(nextTS, 0)
	scheduler.Tick(ctx)
	if r, _ := store.FindResult(ctx, 2001, next); r == nil {
		t.Fatal("later period must be persisted while the earlier period is missing")
	}
	source.missing = ""
	now = now.Add(30 * time.Second)
	scheduler.Tick(ctx)
	scheduler.Tick(ctx)
	if r, _ := store.FindResult(ctx, 2001, missing); r == nil {
		t.Fatal("missing period was not recovered by scheduler")
	}
	for _, event := range []string{"draw_missing", "draw_recovered"} {
		if count := strings.Count(logs.String(), event+" game_id=2001 period_no="+missing); count != 1 {
			t.Errorf("%s count=%d, logs: %s", event, count, logs.String())
		}
	}
	t.Log(logs.String())
}

func TestSchedulerUsesLatestFromSharedOfficialThrottleWindow(t *testing.T) {
	const newer = "20261209002"
	drawTS, err := PeriodDrawUnix(2001, newer)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Unix(drawTS, 0)
	var latestRequests atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/kaijiang/ygsc.json" {
			http.NotFound(w, r)
			return
		}
		latestRequests.Add(1)
		_, _ = w.Write([]byte(`{"issue":"20261209002","draw_code":"1,2,3,4,5,6,7,8,9,10"}`))
	}))
	defer server.Close()
	local := NewLocal()
	local.now = func() time.Time { return now }
	source := NewOfficial(server.URL, local)
	source.now = local.now
	store := newMemoryResultStore()
	service := NewService(source, store)
	service.now = local.now
	ctx := context.Background()
	// A settlement lookup consumes the slot just before the scheduler's tick.
	if r, err := service.Result(ctx, 2001, "20261209001"); r != nil || err == nil {
		t.Fatalf("missing draw unexpectedly found: %+v %v", r, err)
	}
	NewScheduler(service, nil, time.Second).Tick(ctx)
	if r, err := store.FindResult(ctx, 2001, newer); r == nil || err != nil || latestRequests.Load() != 1 {
		t.Fatalf("scheduler result=%+v err=%v latest requests=%d", r, err, latestRequests.Load())
	}
}

type capturedEvent struct {
	gameID    int
	eventType string
	data      any
}

type captureBroadcaster struct {
	events []capturedEvent
}

func (b *captureBroadcaster) Broadcast(gameID int, eventType string, data any) {
	b.events = append(b.events, capturedEvent{gameID: gameID, eventType: eventType, data: data})
}

func TestSchedulerMaterializesAndBroadcastsDrawnPeriod(t *testing.T) {
	drawTS, err := PeriodDrawUnix(2001, "20261209001")
	if err != nil {
		t.Fatal(err)
	}
	now := time.Unix(drawTS-1, 0)
	src := NewLocal()
	src.now = func() time.Time { return now }
	store := newMemoryResultStore()
	svc := NewService(src, store)
	svc.now = func() time.Time { return now }
	broadcaster := &captureBroadcaster{}
	scheduler := NewScheduler(svc, broadcaster, time.Second)

	scheduler.Tick(context.Background())
	if len(broadcaster.events) == 0 {
		t.Fatal("expected initial period_tick events")
	}
	for _, event := range broadcaster.events {
		if event.eventType == "period_drawn" && event.gameID == 2001 {
			t.Fatalf("period_drawn fired before draw time: %+v", event.data)
		}
	}

	now = time.Unix(drawTS, 0)
	scheduler.Tick(context.Background())

	var drawn *Result
	for _, event := range broadcaster.events {
		if event.eventType == "period_drawn" && event.gameID == 2001 {
			drawn, _ = event.data.(*Result)
		}
	}
	if drawn == nil {
		t.Fatal("period_drawn event for game 2001 not found")
	}
	if drawn.PeriodNo != "20261209001" || drawn.Codes != "09,01,07,05,08,10,03,02,06,04" {
		t.Fatalf("unexpected drawn result: %+v", drawn)
	}
	stored, err := store.FindResult(context.Background(), 2001, "20261209001")
	if err != nil || stored == nil {
		t.Fatalf("draw result was not persisted: stored=%v err=%v", stored, err)
	}
}

type memoryControlStore struct{ rows map[int]*GameControl }

func (s *memoryControlStore) Get(ctx context.Context, gameID int) (*GameControl, error) {
	if row, ok := s.rows[gameID]; ok {
		copy := *row
		return &copy, nil
	}
	return &GameControl{GameID: gameID, IsOpen: true}, nil
}

func (s *memoryControlStore) Set(ctx context.Context, gameID int, open bool, actor string, reason string) (*GameControl, error) {
	row := &GameControl{GameID: gameID, IsOpen: open, UpdatedBy: actor, Reason: reason, UpdatedAt: time.Now()}
	s.rows[gameID] = row
	copy := *row
	return &copy, nil
}

func TestSchedulerActorExecutesManualOpenCloseSerially(t *testing.T) {
	src := NewLocal()
	svc := NewService(src, nil)
	broadcaster := &captureBroadcaster{}
	scheduler := NewScheduler(svc, broadcaster, 10*time.Millisecond)
	store := &memoryControlStore{rows: map[int]*GameControl{}}
	scheduler.AttachControlStore(store)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go scheduler.Run(ctx)
	defer func() {
		// 测试结束后让 Run 尽快退出；即使竞态也不影响断言。
		cancel()
	}()

	if err := scheduler.ControlGame(context.Background(), 2001, false, "unit-admin", "test close"); err != nil {
		t.Fatalf("close command: %v", err)
	}
	row, err := store.Get(context.Background(), 2001)
	if err != nil || row.IsOpen {
		t.Fatalf("control row=%+v err=%v", row, err)
	}
	if row.UpdatedBy != "unit-admin" || row.Reason != "test close" {
		t.Fatalf("audit fields not persisted: %+v", row)
	}
	found := false
	for _, event := range broadcaster.events {
		if event.eventType == "game_control_changed" && event.gameID == 2001 {
			found = true
		}
	}
	if !found {
		t.Fatalf("game_control_changed event missing: %+v", broadcaster.events)
	}
	if err := scheduler.ControlGame(context.Background(), 2001, true, "unit-admin", "test open"); err != nil {
		t.Fatalf("open command: %v", err)
	}
	row, _ = store.Get(context.Background(), 2001)
	if !row.IsOpen {
		t.Fatalf("manual open did not persist: %+v", row)
	}
}
