package draw

import (
	"context"
	"fmt"
	"slices"
	"sort"
	"sync"
	"testing"
	"time"
)

// memoryBackfillStore 是 BackfillStore 的内存实现，语义与 Gorm 版一致：
// Enqueue 同键不重置，GapPeriods 只认已定行。
type memoryBackfillStore struct {
	mu        sync.Mutex
	finalized map[string]bool
	tasks     map[string]*BackfillTask
}

func newMemoryBackfillStore() *memoryBackfillStore {
	return &memoryBackfillStore{
		finalized: make(map[string]bool),
		tasks:     make(map[string]*BackfillTask),
	}
}

func (s *memoryBackfillStore) finalize(gameID int, periodNo string) {
	s.finalized[memoryKey(gameID, periodNo)] = true
}

func (s *memoryBackfillStore) GapPeriods(ctx context.Context, gameID int, expected []string) ([]string, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	gaps := make([]string, 0, len(expected))
	for _, periodNo := range expected {
		if !s.finalized[memoryKey(gameID, periodNo)] {
			gaps = append(gaps, periodNo)
		}
	}
	return gaps, nil
}

func (s *memoryBackfillStore) Enqueue(ctx context.Context, gameID int, periodNo string, due time.Time) (bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	key := memoryKey(gameID, periodNo)
	if _, exists := s.tasks[key]; exists {
		return false, nil
	}
	s.tasks[key] = &BackfillTask{
		GameID: gameID, PeriodNo: periodNo,
		State: BackfillStatePending, NextRetryAt: due,
	}
	return true, nil
}

func (s *memoryBackfillStore) DueTasks(ctx context.Context, now time.Time, limit int) ([]BackfillTask, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]BackfillTask, 0)
	for _, task := range s.tasks {
		if task.State == BackfillStatePending && !task.NextRetryAt.After(now) {
			out = append(out, *task)
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if !out[i].NextRetryAt.Equal(out[j].NextRetryAt) {
			return out[i].NextRetryAt.Before(out[j].NextRetryAt)
		}
		if out[i].GameID != out[j].GameID {
			return out[i].GameID < out[j].GameID
		}
		return out[i].PeriodNo < out[j].PeriodNo
	})
	if len(out) > limit {
		out = out[:limit]
	}
	return out, nil
}

func (s *memoryBackfillStore) UpdateTask(ctx context.Context, task BackfillTask) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	copy := task
	s.tasks[memoryKey(task.GameID, task.PeriodNo)] = &copy
	return nil
}

func (s *memoryBackfillStore) task(gameID int, periodNo string) BackfillTask {
	s.mu.Lock()
	defer s.mu.Unlock()
	return *s.tasks[memoryKey(gameID, periodNo)]
}

// stubBackfillSource 模拟官方源：按编程结果/错误应答并计数，绝不本地生成。
type stubBackfillSource struct {
	local   *LocalDrawSource
	results map[string]string // key → codes
	errors  map[string]error
	fetches int
}

func (s *stubBackfillSource) Name() string { return "official_history" }

func (s *stubBackfillSource) CurrentPeriod(ctx context.Context, gameID int) (*Period, error) {
	return s.local.CurrentPeriod(ctx, gameID)
}

func (s *stubBackfillSource) FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	s.fetches++
	key := memoryKey(gameID, periodNo)
	if err, ok := s.errors[key]; ok {
		return nil, err
	}
	codes, ok := s.results[key]
	if !ok {
		return nil, &OfficialNotReadyError{PeriodNo: periodNo, Latest: "history-miss"}
	}
	drawTS, _ := PeriodDrawUnix(gameID, periodNo)
	return &Result{
		GameID: gameID, PeriodNo: periodNo, Codes: codes,
		Numbers: parseCodes(codes), DrawTime: time.Unix(drawTS, 0), Source: "official_history",
	}, nil
}

func backfillFixture(now time.Time) (*Backfiller, *memoryBackfillStore, *memoryResultStore, *stubBackfillSource) {
	local := NewLocal()
	local.now = func() time.Time { return now }
	source := &stubBackfillSource{local: local, results: map[string]string{}, errors: map[string]error{}}
	results := newMemoryResultStore()
	service := NewService(source, results)
	service.now = func() time.Time { return now }
	tasks := newMemoryBackfillStore()
	backfiller := NewBackfiller(service, tasks, BackfillConfig{
		ScanWindow:      72 * time.Hour,
		ScanGrace:       time.Minute,
		RetryInterval:   time.Second,
		RetryHorizon:    24 * time.Hour,
		PerGamePerRound: 1,
	})
	backfiller.now = func() time.Time { return now }
	return backfiller, tasks, results, source
}

func TestExpectedDrawnPeriodsEnumeratesBlueprint(t *testing.T) {
	end := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	periods, err := ExpectedDrawnPeriods(2001, end, 2*time.Hour, time.Minute)
	if err != nil {
		t.Fatal(err)
	}
	if len(periods) == 0 {
		t.Fatal("no periods enumerated")
	}
	if !slices.IsSorted(periods) {
		t.Fatalf("periods not ascending: %v", periods[:4])
	}
	seen := map[string]bool{}
	for _, periodNo := range periods {
		if seen[periodNo] {
			t.Fatalf("duplicate period %s", periodNo)
		}
		seen[periodNo] = true
		drawTS, err := PeriodDrawUnix(2001, periodNo)
		if err != nil {
			t.Fatalf("invalid enumerated period %s", periodNo)
		}
		if drawTS > end.Add(-time.Minute).Unix() || drawTS <= end.Add(-2*time.Hour).Unix() {
			t.Fatalf("period %s draw_ts=%d outside scan bounds", periodNo, drawTS)
		}
	}
	// 2001 每 180 秒一期，2 小时窗口约 40 期。
	if len(periods) < 38 || len(periods) > 42 {
		t.Fatalf("count=%d, want about 40 for two hours of game 2001", len(periods))
	}
}

func TestExpectedDrawnPeriodsCrossesMidnight(t *testing.T) {
	end := time.Date(2020, 1, 2, 0, 30, 0, 0, time.Local)
	periods, err := ExpectedDrawnPeriods(2001, end, time.Hour, time.Minute)
	if err != nil {
		t.Fatal(err)
	}
	var jan1, jan2 int
	for _, periodNo := range periods {
		if periodNo[:8] == "20200101" {
			jan1++
		} else if periodNo[:8] == "20200102" {
			jan2++
		} else {
			t.Fatalf("unexpected period date %s", periodNo)
		}
	}
	if jan1 == 0 || jan2 == 0 {
		t.Fatalf("midnight window jan1=%d jan2=%d, want both non-zero", jan1, jan2)
	}
}

func TestBackfillScanEnqueuesGapsOnceWithoutReset(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, _, _ := backfillFixture(now)
	ctx := context.Background()

	// 预置：大部分窗口期号已定，只留两个缺口。
	expected, err := ExpectedDrawnPeriods(2001, now, backfiller.cfg.ScanWindow, backfiller.cfg.ScanGrace)
	if err != nil {
		t.Fatal(err)
	}
	gap1, gap2 := expected[len(expected)-2], expected[len(expected)-1]
	for _, periodNo := range expected {
		if periodNo != gap1 && periodNo != gap2 {
			tasks.finalize(2001, periodNo)
		}
	}
	for _, gameID := range GameIDs() {
		if gameID == 2001 {
			continue
		}
		others, err := ExpectedDrawnPeriods(gameID, now, backfiller.cfg.ScanWindow, backfiller.cfg.ScanGrace)
		if err != nil {
			t.Fatal(err)
		}
		for _, periodNo := range others {
			tasks.finalize(gameID, periodNo)
		}
	}

	if err := backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	first := tasks.task(2001, gap1)
	if first.State != BackfillStatePending || first.Attempts != 0 {
		t.Fatalf("unexpected new task: %+v", first)
	}
	// 人为推进状态后重扫：同键不得重置。
	first.Attempts = 3
	first.FirstFailureAt = now.Add(-time.Hour)
	_ = tasks.UpdateTask(ctx, first)
	if err := backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	after := tasks.task(2001, gap1)
	if after.Attempts != 3 || !after.FirstFailureAt.Equal(first.FirstFailureAt) {
		t.Fatalf("rescan reset persisted state: %+v", after)
	}
}

func TestBackfillProcessSuccessMarksDoneAndPersists(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, results, source := backfillFixture(now)
	ctx := context.Background()
	periodNo := "20200102001"
	codes := "01,02,03,04,05,06,07,08,09,10"
	source.results[memoryKey(2001, periodNo)] = codes
	if _, err := tasks.Enqueue(ctx, 2001, periodNo, now.Add(-time.Second)); err != nil {
		t.Fatal(err)
	}

	if processed := backfiller.ProcessDue(ctx); processed != 1 {
		t.Fatalf("processed=%d, want 1", processed)
	}
	task := tasks.task(2001, periodNo)
	if task.State != BackfillStateDone || task.Attempts != 0 {
		t.Fatalf("task=%+v, want done without failures", task)
	}
	stored, err := results.FindResult(ctx, 2001, periodNo)
	if err != nil || stored == nil || stored.Codes != codes {
		t.Fatalf("stored=%+v err=%v, want official codes persisted", stored, err)
	}
	if stored.Source != "official_history" {
		t.Fatalf("source=%q, want official_history", stored.Source)
	}
	// 回补行 draw_time 必须是蓝本开奖时刻，与实时行一致。
	drawTS, _ := PeriodDrawUnix(2001, periodNo)
	if stored.DrawTime.Unix() != drawTS {
		t.Fatalf("draw_time=%d, want blueprint %d", stored.DrawTime.Unix(), drawTS)
	}
}

func TestBackfillFailureRetriesPersistentlyThenExpires(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, results, _ := backfillFixture(now)
	backfiller.cfg.RetryHorizon = 3 * time.Second
	ctx := context.Background()
	periodNo := "20200102001"
	if _, err := tasks.Enqueue(ctx, 2001, periodNo, now.Add(-time.Second)); err != nil {
		t.Fatal(err)
	}

	backfiller.ProcessDue(ctx)
	task := tasks.task(2001, periodNo)
	if task.State != BackfillStatePending || task.Attempts != 1 || task.FirstFailureAt.IsZero() {
		t.Fatalf("first failure state: %+v", task)
	}
	firstFailure := task.FirstFailureAt

	// 模拟进程重启：用同一个持久化 store 重建 Backfiller，状态必须原样延续。
	now = now.Add(time.Second)
	backfiller2, _, _, _ := backfillFixture(now)
	backfiller2.store = tasks
	backfiller2.cfg.RetryHorizon = 3 * time.Second
	if task.NextRetryAt.After(now) {
		t.Fatalf("next_retry=%v should be due by %v", task.NextRetryAt, now)
	}
	backfiller2.ProcessDue(ctx)
	task = tasks.task(2001, periodNo)
	if task.Attempts != 2 || !task.FirstFailureAt.Equal(firstFailure) {
		t.Fatalf("restart must continue persisted retry: %+v", task)
	}

	// 超出期限后停止重试，状态 expired，且始终没有虚构落库。
	now = now.Add(3 * time.Second)
	backfiller3, _, _, _ := backfillFixture(now)
	backfiller3.store = tasks
	backfiller3.cfg.RetryHorizon = 3 * time.Second
	backfiller3.ProcessDue(ctx)
	task = tasks.task(2001, periodNo)
	if task.State != BackfillStateExpired {
		t.Fatalf("task=%+v, want expired after horizon", task)
	}
	stored, err := results.FindResult(ctx, 2001, periodNo)
	if err != nil || stored != nil {
		t.Fatalf("stored=%+v err=%v, official-missing period must never be fabricated", stored, err)
	}
}

func TestBackfillRateLimitedDeferralDoesNotCountFailure(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, _, source := backfillFixture(now)
	ctx := context.Background()
	periodNo := "20200102001"
	source.errors[memoryKey(2001, periodNo)] = &OfficialNotReadyError{PeriodNo: periodNo, Latest: "rate-limited"}
	if _, err := tasks.Enqueue(ctx, 2001, periodNo, now.Add(-time.Second)); err != nil {
		t.Fatal(err)
	}
	backfiller.ProcessDue(ctx)
	task := tasks.task(2001, periodNo)
	if task.Attempts != 0 || !task.FirstFailureAt.IsZero() || task.State != BackfillStatePending {
		t.Fatalf("rate-limited must not count as failure: %+v", task)
	}
}

func TestBackfillRoundRobinPreventsSingleGameStarvation(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, _, source := backfillFixture(now)
	ctx := context.Background()
	codes := "01,02,03,04,05,06,07,08,09,10"
	// 2001 积压 5 期，2002 只缺 1 期；一轮之内两款游戏都应各处理 1 期。
	for idx := 1; idx <= 5; idx++ {
		periodNo := fmt.Sprintf("2020010200%d", idx)
		source.results[memoryKey(2001, periodNo)] = codes
		if _, err := tasks.Enqueue(ctx, 2001, periodNo, now.Add(-time.Second)); err != nil {
			t.Fatal(err)
		}
	}
	source.results[memoryKey(2002, "202001020001")] = codes
	if _, err := tasks.Enqueue(ctx, 2002, "202001020001", now.Add(-time.Second)); err != nil {
		t.Fatal(err)
	}

	processed := backfiller.ProcessDue(ctx)
	if processed != 2 {
		t.Fatalf("processed=%d, want 2 (one per game)", processed)
	}
	if tasks.task(2002, "202001020001").State != BackfillStateDone {
		t.Fatal("game 2002 starved by game 2001 backlog")
	}
	var done2001 int
	for idx := 1; idx <= 5; idx++ {
		if tasks.task(2001, fmt.Sprintf("2020010200%d", idx)).State == BackfillStateDone {
			done2001++
		}
	}
	if done2001 != 1 {
		t.Fatalf("game 2001 done=%d, want exactly 1 per round", done2001)
	}
}

func TestBackfillSingleFailureDoesNotBlockOtherPeriods(t *testing.T) {
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	backfiller, tasks, results, source := backfillFixture(now)
	backfiller.cfg.PerGamePerRound = 2
	ctx := context.Background()
	failing, succeeding := "20200102001", "20200102002"
	source.results[memoryKey(2001, succeeding)] = "01,02,03,04,05,06,07,08,09,10"
	for _, periodNo := range []string{failing, succeeding} {
		if _, err := tasks.Enqueue(ctx, 2001, periodNo, now.Add(-time.Second)); err != nil {
			t.Fatal(err)
		}
	}
	backfiller.ProcessDue(ctx)
	if tasks.task(2001, failing).State == BackfillStateDone {
		t.Fatal("official-missing period marked done")
	}
	if tasks.task(2001, succeeding).State != BackfillStateDone {
		t.Fatal("failing period blocked the succeeding one")
	}
	stored, _ := results.FindResult(ctx, 2001, succeeding)
	if stored == nil {
		t.Fatal("succeeding period not persisted")
	}
}
