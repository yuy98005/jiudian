package draw

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sort"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"gorm.io/gorm"
)

// 本文件的集成演练全部在私有 PostgreSQL 实例的事务内运行（结束后回滚），
// 官方开奖响应来自 httptest 回环夹具，不访问真实第三方、不碰共享库。

type officialFixtureServer struct {
	server       *httptest.Server
	requests     atomic.Int32
	historyFiles atomic.Int32
}

// newOfficialFixture 仿照第三方最新/历史接口：latest 永远只报当前期，
// history 按调用方给出的 periodNo→draw_code 表应答，缺失的期号即「官方缺期」。
func newOfficialFixture(t *testing.T, code string, history map[string]string) *officialFixtureServer {
	t.Helper()
	fixture := &officialFixtureServer{}
	latest := `{"issue":"20200102480","draw_code":"10,1,2,4,9,3,6,8,7,5","draw_time":"2020-01-02 23:58:20","name":"英国赛车"}`
	keys := make([]string, 0, len(history))
	for periodNo := range history {
		keys = append(keys, periodNo)
	}
	sort.Strings(keys)
	rows := make([]string, 0, len(keys))
	for _, periodNo := range keys {
		rows = append(rows, fmt.Sprintf(`{"draw_code":%q,"pc_issue":[%q,"12:00:00"]}`, history[periodNo], periodNo+"期"))
	}
	historyBody := `{"data":{"list":[` + strings.Join(rows, ",") + `]}}`
	fixture.server = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fixture.requests.Add(1)
		switch r.URL.Path {
		case "/kaijiang/" + code + ".json":
			_, _ = w.Write([]byte(latest))
		case "/kaijiang/history/" + code + ".json":
			fixture.historyFiles.Add(1)
			_, _ = w.Write([]byte(historyBody))
		default:
			http.NotFound(w, r)
		}
	}))
	t.Cleanup(fixture.server.Close)
	return fixture
}

// rotatePermutation 生成合法的赛车号码（1-10 不重复），按期序旋转便于逐期区分。
func rotatePermutation(shift int) string {
	nums := make([]string, 10)
	for i := 0; i < 10; i++ {
		nums[i] = fmt.Sprintf("%d", (i+shift)%10+1)
	}
	return strings.Join(nums, ",")
}

type backfillIntegrationEnv struct {
	tx         *gorm.DB
	results    *GormResultStore
	tasks      *GormBackfillStore
	backfiller *Backfiller
	fixture    *officialFixtureServer
	now        time.Time
}

func periodIndexShift(periodNo string) int {
	var idx int
	_, _ = fmt.Sscanf(periodNo[8:], "%d", &idx)
	return idx
}

// newBackfillIntegrationEnv 在事务内搭建：realtime 预填除缺口外的全部窗口期号，
// 返回可直接扫描/处理的 Backfiller。now 固定为 2020-01-02 12:00（本地时区）。
func newBackfillIntegrationEnv(t *testing.T, history map[string]string, scanWindow time.Duration) *backfillIntegrationEnv {
	t.Helper()
	db := integrationDB(t)
	tx := db.Begin()
	t.Cleanup(func() { tx.Rollback() })
	// 共享测试库会保留历史补取任务；本用例只验证 2020-01-02 窗口，
	// 必须在同一回滚事务内清掉该游戏旧任务和旧窗口结果，避免把历史污染当成本轮扫描。
	if err := tx.Exec(`DELETE FROM draw_backfill_tasks`).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`DELETE FROM draws WHERE game_id = 2001 AND period_no LIKE '20200102%'`).Error; err != nil {
		t.Fatal(err)
	}

	fixture := newOfficialFixture(t, "ygsc", history)
	now := time.Date(2020, 1, 2, 12, 0, 0, 0, time.Local)
	local := NewLocal()
	local.now = func() time.Time { return now }
	official := NewOfficial(fixture.server.URL, local)
	official.client = fixture.server.Client()
	official.minInterval = 0
	results := NewGormResultStore(tx)
	service := NewService(official, results)
	service.now = func() time.Time { return now }
	tasks := NewGormBackfillStore(tx)
	backfiller := NewBackfiller(service, tasks, BackfillConfig{
		ScanWindow:      scanWindow,
		ScanGrace:       time.Minute,
		RetryInterval:   time.Second,
		RetryHorizon:    24 * time.Hour,
		PerGamePerRound: 64,
		BatchPerRound:   256,
		Games:           []int{2001},
	})
	backfiller.now = func() time.Time { return now }
	return &backfillIntegrationEnv{tx: tx, results: results, tasks: tasks, backfiller: backfiller, fixture: fixture, now: now}
}

// fillRealtime 用实时路径同一写入口（SaveResult）预填指定期号。
func (env *backfillIntegrationEnv) fillRealtime(t *testing.T, periodNo string) {
	t.Helper()
	drawTS, err := PeriodDrawUnix(2001, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	codes := formatCodes(parseCodes(rotatePermutation(periodIndexShift(periodNo))))
	result := &Result{
		GameID: 2001, PeriodNo: periodNo, Codes: codes,
		Numbers: parseCodes(codes), DrawTime: time.Unix(drawTS, 0), Source: "official",
	}
	if err := env.results.SaveResult(context.Background(), result); err != nil {
		t.Fatalf("realtime fill %s: %v", periodNo, err)
	}
}

type drawRowSnapshot struct {
	PeriodNo   string
	DrawResult string
	Status     int16
	DrawTime   time.Time
	Source     string
}

func (env *backfillIntegrationEnv) drawRow(t *testing.T, periodNo string) *drawRowSnapshot {
	t.Helper()
	var rows []drawRowSnapshot
	err := env.tx.Raw(`SELECT period_no, draw_result, status, draw_time, source FROM draws
		WHERE game_id = 2001 AND period_no = ?`, periodNo).Scan(&rows).Error
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) == 0 {
		return nil
	}
	return &rows[0]
}

func (env *backfillIntegrationEnv) taskRow(t *testing.T, periodNo string) BackfillTask {
	t.Helper()
	var rows []backfillTaskRow
	err := env.tx.Raw(`SELECT game_id, period_no, state, attempts, first_failure_at, next_retry_at, last_error, finished_at
		FROM draw_backfill_tasks WHERE game_id = 2001 AND period_no = ?`, periodNo).Scan(&rows).Error
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) == 0 {
		return BackfillTask{State: "absent"}
	}
	return taskFromRow(rows[0])
}

func (env *backfillIntegrationEnv) countTasks(t *testing.T, state string) int {
	t.Helper()
	var count int64
	if err := env.tx.Raw(`SELECT count(*) FROM draw_backfill_tasks WHERE state = ?`, state).Scan(&count).Error; err != nil {
		t.Fatal(err)
	}
	return int(count)
}

func drainBackfill(t *testing.T, backfiller *Backfiller) {
	t.Helper()
	for round := 0; round < 40; round++ {
		if backfiller.ProcessDue(context.Background()) == 0 {
			return
		}
	}
	t.Fatal("backfill did not drain within 40 rounds")
}

// setupWindowWithGaps 预填扫描窗口内除 gaps 外的全部期号（模拟实时摄入），
// gaps 即停机窗口/零散缺期，返回窗口全部期号便于断言。
func setupWindowWithGaps(t *testing.T, env *backfillIntegrationEnv, gaps map[string]bool) []string {
	t.Helper()
	expected, err := ExpectedDrawnPeriods(2001, env.now, env.backfiller.cfg.ScanWindow, env.backfiller.cfg.ScanGrace)
	if err != nil {
		t.Fatal(err)
	}
	for _, periodNo := range expected {
		if !gaps[periodNo] {
			env.fillRealtime(t, periodNo)
		}
	}
	return expected
}

func gapSet(periods ...string) map[string]bool {
	out := make(map[string]bool, len(periods))
	for _, periodNo := range periods {
		out[periodNo] = true
	}
	return out
}

func jan2Periods(prefix string, indexes ...int) []string {
	out := make([]string, 0, len(indexes))
	for _, idx := range indexes {
		out = append(out, fmt.Sprintf("%s%03d", prefix, idx))
	}
	return out
}

func TestBackfillRehearsalOutageAndScatteredRecovery(t *testing.T) {
	// 停机窗口：20200102 第 100-110 期连续缺失；零散缺期：第 5、77 期。
	gapList := append(jan2Periods("20200102", 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110),
		jan2Periods("20200102", 5, 77)...)
	history := make(map[string]string, len(gapList))
	for _, periodNo := range gapList {
		history[periodNo] = rotatePermutation(periodIndexShift(periodNo))
	}
	env := newBackfillIntegrationEnv(t, history, 12*time.Hour)
	gaps := gapSet(gapList...)
	expected := setupWindowWithGaps(t, env, gaps)
	ctx := context.Background()

	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	if got := env.countTasks(t, BackfillStatePending); got != len(gapList) {
		t.Fatalf("scan enqueued %d tasks, want %d ( outage window + scattered )", got, len(gapList))
	}
	for _, periodNo := range expected {
		if gaps[periodNo] {
			continue
		}
		if task := env.taskRow(t, periodNo); task.State != "absent" {
			t.Fatalf("realtime-filled period %s must never become a backfill task", periodNo)
		}
	}

	drainBackfill(t, env.backfiller)
	if got := env.countTasks(t, BackfillStateDone); got != len(gapList) {
		t.Fatalf("done=%d, want %d", got, len(gapList))
	}

	// 缺口全部补齐：行数据与实时行同形同义。
	for _, periodNo := range gapList {
		row := env.drawRow(t, periodNo)
		if row == nil {
			t.Fatalf("gap period %s still missing after recovery", periodNo)
		}
		wantCodes := formatCodes(parseCodes(rotatePermutation(periodIndexShift(periodNo))))
		drawTS, _ := PeriodDrawUnix(2001, periodNo)
		if row.Status != 1 || row.DrawResult != wantCodes {
			t.Fatalf("backfilled row %s = %+v, want status 1 codes %q", periodNo, row, wantCodes)
		}
		if row.DrawTime.Unix() != drawTS {
			t.Fatalf("backfilled row %s draw_time=%d, want blueprint %d (realtime identical)", periodNo, row.DrawTime.Unix(), drawTS)
		}
		// official_history 也是实时补取路径自身会写出的来源值（RIZ-1312 实证），消费方无法区分。
		if row.Source != "official" && row.Source != "official_history" {
			t.Fatalf("backfilled row %s source=%q outside realtime value set", periodNo, row.Source)
		}
		stored, err := env.results.FindResult(ctx, 2001, periodNo)
		if err != nil || stored == nil || len(stored.Numbers) != 10 {
			t.Fatalf("consumer read for %s = %+v err=%v, must be indistinguishable", periodNo, stored, err)
		}
	}

	// 重复执行：扫描无新任务、处理零取号、官方请求数不再增长。
	before := env.fixture.requests.Load()
	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	if got := env.countTasks(t, BackfillStatePending); got != 0 {
		t.Fatalf("repeat scan left %d pending tasks, want 0", got)
	}
	if processed := drainBackfillCount(env.backfiller); processed != 0 {
		t.Fatalf("repeat run processed %d tasks, want 0", processed)
	}
	if after := env.fixture.requests.Load(); after != before {
		t.Fatalf("repeat run hit official %d more times, want 0 (store-first dedupe)", after-before)
	}

	// 已回补结果不可被覆盖：即使上游给出不同号码，红线路径保持首次落库。
	victim := gapList[0]
	drawTS, _ := PeriodDrawUnix(2001, victim)
	forged := &Result{
		GameID: 2001, PeriodNo: victim, Codes: "10,09,08,07,06,05,04,03,02,01",
		Numbers: parseCodes("10,09,08,07,06,05,04,03,02,01"), DrawTime: time.Unix(drawTS, 0), Source: "official",
	}
	if err := env.results.SaveResult(ctx, forged); err != nil {
		t.Fatal(err)
	}
	row := env.drawRow(t, victim)
	if row.DrawResult != formatCodes(parseCodes(rotatePermutation(periodIndexShift(victim)))) {
		t.Fatalf("finalized backfill row overwritten: %+v", row)
	}
	t.Logf("outage window %d periods + %d scattered recovered; repeat execution zero-refetch; rows immutable",
		11, 2)
}

func drainBackfillCount(backfiller *Backfiller) int {
	total := 0
	for round := 0; round < 40; round++ {
		processed := backfiller.ProcessDue(context.Background())
		total += processed
		if processed == 0 {
			return total
		}
	}
	return total
}

func TestBackfillRehearsalOfficialMissingExpiresWithoutFabrication(t *testing.T) {
	// 官方缺期：20200102077 不在历史接口里；邻期 20200102078 正常。
	present := "20200102078"
	missing := "20200102077"
	history := map[string]string{present: rotatePermutation(78)}
	env := newBackfillIntegrationEnv(t, history, 12*time.Hour)
	env.backfiller.cfg.RetryHorizon = 3 * time.Second
	gaps := gapSet(present, missing)
	setupWindowWithGaps(t, env, gaps)
	ctx := context.Background()
	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}

	drainBackfill(t, env.backfiller)
	if row := env.drawRow(t, present); row == nil || row.Status != 1 {
		t.Fatalf("official-present neighbor not backfilled: %+v", row)
	}
	if row := env.drawRow(t, missing); row != nil {
		t.Fatalf("official-missing period fabricated: %+v", row)
	}
	task := env.taskRow(t, missing)
	if task.State != BackfillStatePending || task.Attempts == 0 || task.FirstFailureAt.IsZero() {
		t.Fatalf("official-missing task=%+v, want pending with recorded failure", task)
	}

	// 推进时钟超过期限：停止重试并标记 expired，仍不写库。
	expiredNow := env.now.Add(4 * time.Second)
	env.backfiller.now = func() time.Time { return expiredNow }
	env.backfiller.ProcessDue(ctx)
	task = env.taskRow(t, missing)
	if task.State != BackfillStateExpired {
		t.Fatalf("task=%+v, want expired after horizon", task)
	}
	if row := env.drawRow(t, missing); row != nil {
		t.Fatalf("expired official-missing period fabricated: %+v", row)
	}
	t.Logf("official-missing period retried then expired without fabrication; neighbor backfilled")
}

func TestBackfillRehearsalPlaceholderFilledFinalRowUntouched(t *testing.T) {
	placeholderPeriod := "20200102050"
	finalPeriod := "20200102051"
	history := map[string]string{
		placeholderPeriod: rotatePermutation(50),
		finalPeriod:       rotatePermutation(99), // 与已落库结果不同：验证不被覆盖
	}
	env := newBackfillIntegrationEnv(t, history, 12*time.Hour)
	gaps := gapSet(placeholderPeriod)
	setupWindowWithGaps(t, env, gaps)
	ctx := context.Background()

	// 占位行：已建行但无号码未开奖（例如提前物化）。
	if err := env.tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time, source)
		VALUES (2001, ?, '', 0, now(), 'manual')`, placeholderPeriod).Error; err != nil {
		t.Fatal(err)
	}
	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	if task := env.taskRow(t, placeholderPeriod); task.State != BackfillStatePending {
		t.Fatalf("placeholder not enqueued: %+v", task)
	}
	drainBackfill(t, env.backfiller)
	row := env.drawRow(t, placeholderPeriod)
	wantCodes := formatCodes(parseCodes(rotatePermutation(50)))
	if row == nil || row.Status != 1 || row.DrawResult != wantCodes {
		t.Fatalf("placeholder after backfill = %+v, want filled %q", row, wantCodes)
	}

	// 已定行与上游不一致也绝不入队、不改写。
	finalRow := env.drawRow(t, finalPeriod)
	if finalRow == nil {
		t.Fatalf("realtime row %s missing in fixture", finalPeriod)
	}
	if task := env.taskRow(t, finalPeriod); task.State != "absent" {
		t.Fatalf("finalized realtime row enqueued for backfill: %+v", task)
	}
	drainBackfill(t, env.backfiller)
	if after := env.drawRow(t, finalPeriod); after.DrawResult != finalRow.DrawResult {
		t.Fatalf("finalized row changed after backfill cycles: before=%q after=%q", finalRow.DrawResult, after.DrawResult)
	}
	t.Logf("placeholder row filled with official codes; finalized realtime row untouched despite upstream divergence")
}

func TestBackfillRehearsalNonFinalRowWithCodesCorrected(t *testing.T) {
	// RIZ-1368 owner-fix-1 回归（上游复验复现）：status=0 但带非空号码的脏行，
	// 扫描正确识别为缺口后，处理必须真正请求官方并把行补正为已定，
	// 不得把脏号码当缓存命中直接写 done。
	const dirtyPeriod = "20200102050"
	officialCodes := rotatePermutation(2) // 与下方脏行号码不同，验证行确实被官方结果补正
	history := map[string]string{dirtyPeriod: officialCodes}
	env := newBackfillIntegrationEnv(t, history, 12*time.Hour)
	gaps := gapSet(dirtyPeriod)
	setupWindowWithGaps(t, env, gaps)
	ctx := context.Background()

	dirtyCodes := "04,05,06,07,08,09,10,01,02,03"
	if err := env.tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time, source)
		VALUES (2001, ?, ?, 0, now(), 'manual')`, dirtyPeriod, dirtyCodes).Error; err != nil {
		t.Fatal(err)
	}
	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	if task := env.taskRow(t, dirtyPeriod); task.State != BackfillStatePending {
		t.Fatalf("non-final row with codes not enqueued: %+v", task)
	}

	before := env.fixture.requests.Load()
	drainBackfill(t, env.backfiller)
	if got := env.fixture.requests.Load() - before; got == 0 {
		t.Fatal("backfill marked done without ever asking official (cache-hit defect)")
	}
	task := env.taskRow(t, dirtyPeriod)
	if task.State != BackfillStateDone {
		t.Fatalf("task=%+v, want done", task)
	}
	row := env.drawRow(t, dirtyPeriod)
	wantCodes := formatCodes(parseCodes(officialCodes))
	if row == nil || row.Status != 1 || row.DrawResult != wantCodes || row.Source != "official_history" {
		t.Fatalf("row=%+v, want status=1 source=official_history codes=%q", row, wantCodes)
	}
	t.Logf("non-final row with stale codes corrected to official result after real fetch (requests>0)")
}

func TestBackfillRehearsalRestartContinuesPersistedRetry(t *testing.T) {
	missing := "20200102077"
	env := newBackfillIntegrationEnv(t, map[string]string{}, 12*time.Hour)
	gaps := gapSet(missing)
	setupWindowWithGaps(t, env, gaps)
	ctx := context.Background()
	if err := env.backfiller.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	env.backfiller.ProcessDue(ctx)
	first := env.taskRow(t, missing)
	if first.Attempts != 1 || first.FirstFailureAt.IsZero() {
		t.Fatalf("first failure not persisted: %+v", first)
	}

	// 模拟进程重启：全新 Backfiller/Service 实例，同一数据库。
	second := nowPlus(env.now, time.Second)
	official := NewOfficial(env.fixture.server.URL, NewLocal())
	official.client = env.fixture.server.Client()
	official.minInterval = 0
	service := NewService(official, env.results)
	service.now = func() time.Time { return second }
	restarted := NewBackfiller(service, env.tasks, BackfillConfig{
		ScanWindow: 12 * time.Hour, ScanGrace: time.Minute,
		RetryInterval: time.Second, RetryHorizon: 24 * time.Hour,
		PerGamePerRound: 64, BatchPerRound: 256, Games: []int{2001},
	})
	restarted.now = func() time.Time { return second }

	// 重启后的扫描不得重置已有任务状态。
	if err := restarted.Scan(ctx); err != nil {
		t.Fatal(err)
	}
	afterScan := env.taskRow(t, missing)
	if afterScan.Attempts != 1 || !afterScan.FirstFailureAt.Equal(first.FirstFailureAt) {
		t.Fatalf("post-restart scan reset retry state: %+v", afterScan)
	}
	restarted.ProcessDue(ctx)
	continued := env.taskRow(t, missing)
	if continued.Attempts != 2 || !continued.FirstFailureAt.Equal(first.FirstFailureAt) {
		t.Fatalf("retry did not continue from persisted state: %+v", continued)
	}
	t.Logf("restart preserved attempts=%d→%d first_failure=%s", first.Attempts, continued.Attempts,
		continued.FirstFailureAt.Format(time.RFC3339))
}

func nowPlus(t time.Time, d time.Duration) time.Time { return t.Add(d) }
