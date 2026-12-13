package draw

import (
	"context"
	"errors"
	"fmt"
	"log"
	"slices"
	"time"

	"gorm.io/gorm"
)

// Backfiller 是追溯回补架构：启动与运行期按游戏扫描蓝本应开奖期号与 draws
// 实落行的缺口，把缺口登记为持久化任务后逐期重试，直至成功或超出期限。
// 设计红线：
//   - 只经 Service.Result 取号落库，调用方必须注入 official-only 的 Service，
//     绝不使用 local/auto 回退源，避免停机窗口被填入虚构号码；
//   - 任务状态持久化在 draw_backfill_tasks，进程重启后扫描不重置已有状态；
//   - draws 唯一约束与 SaveResult 的不可覆盖红线保证重复回补不产生重复行、
//     也不覆盖已定结果，占位行（空号码/未开）允许补全。
const (
	BackfillStatePending = "pending"
	BackfillStateDone    = "done"
	BackfillStateExpired = "expired"
)

// BackfillTask 是持久化重试状态；first_failure_at 为 NULL 时以零值表示。
type BackfillTask struct {
	GameID         int
	PeriodNo       string
	State          string
	Attempts       int
	FirstFailureAt time.Time
	NextRetryAt    time.Time
	LastError      string
	FinishedAt     time.Time
}

// BackfillStore 是回补任务的持久化边界。
type BackfillStore interface {
	// GapPeriods 返回 expected 中尚无已定开奖行（status=1 且号码非空）的期号，
	// 覆盖整行缺失与占位行两类；顺序保持 expected 原序。
	GapPeriods(ctx context.Context, gameID int, expected []string) ([]string, error)
	// Enqueue 登记新任务；同键已存在时不重置其状态、次数与期限。
	Enqueue(ctx context.Context, gameID int, periodNo string, due time.Time) (bool, error)
	DueTasks(ctx context.Context, now time.Time, limit int) ([]BackfillTask, error)
	UpdateTask(ctx context.Context, task BackfillTask) error
}

type backfillTaskRow struct {
	GameID         int        `gorm:"column:game_id;primaryKey"`
	PeriodNo       string     `gorm:"column:period_no;primaryKey"`
	State          string     `gorm:"column:state"`
	Attempts       int        `gorm:"column:attempts"`
	FirstFailureAt *time.Time `gorm:"column:first_failure_at"`
	NextRetryAt    time.Time  `gorm:"column:next_retry_at"`
	LastError      string     `gorm:"column:last_error"`
	FinishedAt     *time.Time `gorm:"column:finished_at"`
}

func (backfillTaskRow) TableName() string { return "draw_backfill_tasks" }

type GormBackfillStore struct {
	db *gorm.DB
}

func NewGormBackfillStore(db *gorm.DB) *GormBackfillStore {
	return &GormBackfillStore{db: db}
}

func (s *GormBackfillStore) GapPeriods(ctx context.Context, gameID int, expected []string) ([]string, error) {
	if len(expected) == 0 {
		return nil, nil
	}
	var rows []drawRow
	// 期号定宽有序，范围扫描即可命中索引；窗口上千期时避免巨型 IN 参数列表。
	if err := s.db.WithContext(ctx).
		Select("period_no", "draw_result", "status").
		Where("game_id = ? AND period_no >= ? AND period_no <= ?", gameID, expected[0], expected[len(expected)-1]).
		Find(&rows).Error; err != nil {
		return nil, err
	}
	finalized := make(map[string]bool, len(rows))
	for _, row := range rows {
		if row.Status == 1 && row.DrawResult != "" {
			finalized[row.PeriodNo] = true
		}
	}
	gaps := make([]string, 0, len(expected))
	for _, periodNo := range expected {
		if !finalized[periodNo] {
			gaps = append(gaps, periodNo)
		}
	}
	return gaps, nil
}

func (s *GormBackfillStore) Enqueue(ctx context.Context, gameID int, periodNo string, due time.Time) (bool, error) {
	result := s.db.WithContext(ctx).Exec(`INSERT INTO draw_backfill_tasks
		(game_id, period_no, state, next_retry_at)
		VALUES (?, ?, 'pending', ?)
		ON CONFLICT (game_id, period_no) DO NOTHING`, gameID, periodNo, due)
	if result.Error != nil {
		return false, result.Error
	}
	return result.RowsAffected > 0, nil
}

func (s *GormBackfillStore) DueTasks(ctx context.Context, now time.Time, limit int) ([]BackfillTask, error) {
	var rows []backfillTaskRow
	err := s.db.WithContext(ctx).
		Where("state = 'pending' AND next_retry_at <= ?", now).
		Order("period_no DESC, game_id ASC, next_retry_at ASC").
		Limit(limit).
		Find(&rows).Error
	if err != nil {
		return nil, err
	}
	tasks := make([]BackfillTask, 0, len(rows))
	for _, row := range rows {
		tasks = append(tasks, taskFromRow(row))
	}
	return tasks, nil
}

func (s *GormBackfillStore) UpdateTask(ctx context.Context, task BackfillTask) error {
	var firstFailure, finished any
	if !task.FirstFailureAt.IsZero() {
		firstFailure = task.FirstFailureAt
	}
	if !task.FinishedAt.IsZero() {
		finished = task.FinishedAt
	}
	return s.db.WithContext(ctx).Exec(`UPDATE draw_backfill_tasks
		SET state = ?, attempts = ?, first_failure_at = ?, next_retry_at = ?,
			last_error = ?, finished_at = ?, updated_at = now()
		WHERE game_id = ? AND period_no = ?`,
		task.State, task.Attempts, firstFailure, task.NextRetryAt,
		task.LastError, finished, task.GameID, task.PeriodNo,
	).Error
}

func taskFromRow(row backfillTaskRow) BackfillTask {
	task := BackfillTask{
		GameID:      row.GameID,
		PeriodNo:    row.PeriodNo,
		State:       row.State,
		Attempts:    row.Attempts,
		NextRetryAt: row.NextRetryAt,
		LastError:   row.LastError,
	}
	if row.FirstFailureAt != nil {
		task.FirstFailureAt = *row.FirstFailureAt
	}
	if row.FinishedAt != nil {
		task.FinishedAt = *row.FinishedAt
	}
	return task
}

// ExpectedDrawnPeriods 枚举蓝本中开奖时刻落在 (end-window, end-grace] 的期号。
// grace 让刚开奖的期先由实时调度器处理，避免回补与实时路径争抢同一取号窗口。
func ExpectedDrawnPeriods(gameID int, end time.Time, window, grace time.Duration) ([]string, error) {
	cfg, ok := gameCfgs[gameID]
	if !ok {
		return nil, fmt.Errorf("unknown game %d", gameID)
	}
	latest := end.Add(-grace).Unix()
	earliest := end.Add(-window).Unix()
	if earliest >= latest {
		return nil, nil
	}
	endLocal := end.In(drawLocation)
	dayEnd := time.Date(endLocal.Year(), endLocal.Month(), endLocal.Day(), 0, 0, 0, 0, drawLocation)
	days := int(window/(24*time.Hour)) + 2
	periods := make([]string, 0, days*cfg.PeriodsPerDay)
	for d := 0; d < days; d++ {
		day := dayEnd.AddDate(0, 0, -d)
		for idx := int64(1); idx <= int64(cfg.PeriodsPerDay); idx++ {
			drawTS := day.Unix() + int64(cfg.OpenPhase) + idx*int64(cfg.PeriodSeconds)
			if drawTS > latest || drawTS <= earliest {
				continue
			}
			periods = append(periods, fmt.Sprintf("%s%0*d", day.Format("20060102"), cfg.PeriodDigits, idx))
		}
	}
	// 期号为定宽日期+序号，字典序即时间序。
	slices.Sort(periods)
	return periods, nil
}

type BackfillConfig struct {
	ScanWindow      time.Duration // 扫描回溯范围，默认 72h（覆盖 42h 停机实证窗口）
	ScanGrace       time.Duration // 跳过刚开奖、仍属实时调度责任的期
	ScanInterval    time.Duration // 运行期重扫间隔
	RoundInterval   time.Duration // 任务处理轮次间隔
	RetryInterval   time.Duration // 失败后基础重试间隔（指数退避基数）
	RetryHorizon    time.Duration // 首次失败后放弃期限
	BatchPerRound   int           // 每轮读取的到期任务上限
	PerGamePerRound int           // 每轮每游戏最多处理任务数，防止单游戏积压饿死其他游戏
	Games           []int         // 扫描游戏范围；nil 表示全部蓝本游戏
}

func (cfg BackfillConfig) withDefaults() BackfillConfig {
	if cfg.ScanWindow <= 0 {
		cfg.ScanWindow = 72 * time.Hour
	}
	if cfg.ScanGrace <= 0 {
		cfg.ScanGrace = 2 * time.Minute
	}
	if cfg.ScanInterval <= 0 {
		cfg.ScanInterval = 5 * time.Minute
	}
	if cfg.RoundInterval <= 0 {
		cfg.RoundInterval = 2 * time.Second
	}
	if cfg.RetryInterval <= 0 {
		cfg.RetryInterval = 5 * time.Minute
	}
	if cfg.RetryHorizon <= 0 {
		cfg.RetryHorizon = 24 * time.Hour
	}
	if cfg.BatchPerRound <= 0 {
		cfg.BatchPerRound = 64
	}
	if cfg.PerGamePerRound <= 0 {
		cfg.PerGamePerRound = 1
	}
	return cfg
}

type Backfiller struct {
	service *Service
	store   BackfillStore
	cfg     BackfillConfig
	now     func() time.Time

	dueFailures  int
	dueAllowedAt time.Time
}

// NewBackfiller 的 service 必须是 official-only（不可回退 local 生成）。
func NewBackfiller(service *Service, store BackfillStore, cfg BackfillConfig) *Backfiller {
	return &Backfiller{
		service: service,
		store:   store,
		cfg:     cfg.withDefaults(),
		now:     time.Now,
	}
}

func (b *Backfiller) retryBackoff(attempts int) time.Duration {
	delay := b.cfg.RetryInterval
	for i := 1; i < attempts && delay < time.Hour; i++ {
		delay *= 2
	}
	if delay > time.Hour {
		delay = time.Hour
	}
	return delay
}

// Scan 按游戏枚举应有期号并登记缺口；已存在的任务保持原状态。
func (b *Backfiller) scanGames() []int {
	if len(b.cfg.Games) > 0 {
		return b.cfg.Games
	}
	return GameIDs()
}

func (b *Backfiller) Scan(ctx context.Context) error {
	now := b.now()
	var firstErr error
	for _, gameID := range b.scanGames() {
		// 单游戏扫描失败只记日志并继续其余游戏，下个扫描周期自然重试。
		if err := b.scanGame(ctx, gameID, now); err != nil {
			log.Printf("draw_backfill_scan_error game_id=%d err=%q", gameID, err)
			if firstErr == nil {
				firstErr = err
			}
		}
	}
	return firstErr
}

func (b *Backfiller) scanGame(ctx context.Context, gameID int, now time.Time) error {
	expected, err := ExpectedDrawnPeriods(gameID, now, b.cfg.ScanWindow, b.cfg.ScanGrace)
	if err != nil {
		return err
	}
	gaps, err := b.store.GapPeriods(ctx, gameID, expected)
	if err != nil {
		return err
	}
	newTasks := 0
	for _, periodNo := range gaps {
		inserted, err := b.store.Enqueue(ctx, gameID, periodNo, now)
		if err != nil {
			return err
		}
		if inserted {
			newTasks++
		}
	}
	if len(gaps) > 0 {
		log.Printf("draw_backfill_scan game_id=%d gaps=%d new=%d", gameID, len(gaps), newTasks)
	}
	return nil
}

// ProcessDue 处理一轮到期任务，返回本轮实际执行取号的任务数。
func (b *Backfiller) ProcessDue(ctx context.Context) int {
	now := b.now()
	if !b.dueAllowedAt.IsZero() && now.Before(b.dueAllowedAt) {
		return 0
	}
	tasks, err := b.store.DueTasks(ctx, now, b.cfg.BatchPerRound)
	if err != nil {
		// 连续读库失败（例如迁移未应用）按指数退避，避免每轮刷屏。
		b.dueFailures++
		delay := b.cfg.RoundInterval << min(b.dueFailures, 8)
		if delay > b.cfg.ScanInterval {
			delay = b.cfg.ScanInterval
		}
		b.dueAllowedAt = now.Add(delay)
		log.Printf("draw_backfill_due_error failures=%d err=%q", b.dueFailures, err)
		return 0
	}
	b.dueFailures = 0
	b.dueAllowedAt = time.Time{}
	perGame := make(map[int]int)
	processed := 0
	for _, task := range tasks {
		if task.State != BackfillStatePending {
			continue
		}
		if perGame[task.GameID] >= b.cfg.PerGamePerRound {
			continue
		}
		perGame[task.GameID]++
		b.processTask(ctx, task, now)
		processed++
	}
	return processed
}

func (b *Backfiller) processTask(ctx context.Context, task BackfillTask, now time.Time) {
	if !task.FirstFailureAt.IsZero() && now.Sub(task.FirstFailureAt) >= b.cfg.RetryHorizon {
		task.State = BackfillStateExpired
		task.FinishedAt = now
		log.Printf("draw_backfill_expired game_id=%d period_no=%s attempts=%d", task.GameID, task.PeriodNo, task.Attempts)
		b.persist(task)
		return
	}
	result, err := b.service.Result(ctx, task.GameID, task.PeriodNo)
	if err == nil {
		task.State = BackfillStateDone
		task.FinishedAt = now
		task.LastError = ""
		log.Printf("draw_backfill_done game_id=%d period_no=%s source=%s attempts=%d",
			task.GameID, task.PeriodNo, result.Source, task.Attempts)
		b.persist(task)
		return
	}
	if ctx.Err() != nil {
		return
	}
	var notReady *OfficialNotReadyError
	if errors.Is(err, ErrPeriodNotDrawn) || (errors.As(err, &notReady) && notReady.Latest == "rate-limited") {
		// 未到开奖时刻或共享限频窗口被实时路径占用：不算失败，下一轮再来。
		task.NextRetryAt = now.Add(b.cfg.RoundInterval)
		b.persist(task)
		return
	}
	task.Attempts++
	if task.FirstFailureAt.IsZero() {
		task.FirstFailureAt = now
	}
	task.LastError = err.Error()
	if now.Sub(task.FirstFailureAt) >= b.cfg.RetryHorizon {
		task.State = BackfillStateExpired
		task.FinishedAt = now
		log.Printf("draw_backfill_expired game_id=%d period_no=%s attempts=%d", task.GameID, task.PeriodNo, task.Attempts)
	} else {
		task.NextRetryAt = now.Add(b.retryBackoff(task.Attempts))
	}
	b.persist(task)
}

func (b *Backfiller) persist(task BackfillTask) {
	if err := b.store.UpdateTask(context.Background(), task); err != nil {
		log.Printf("draw_backfill_persist_error game_id=%d period_no=%s err=%q", task.GameID, task.PeriodNo, err)
	}
}

// Run 启动即扫描一次，随后按轮次处理到期任务、按间隔重扫缺口。
func (b *Backfiller) Run(ctx context.Context) {
	if err := b.Scan(ctx); err != nil {
		log.Printf("draw_backfill_scan_error err=%q", err)
	}
	round := time.NewTicker(b.cfg.RoundInterval)
	rescan := time.NewTicker(b.cfg.ScanInterval)
	defer round.Stop()
	defer rescan.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-round.C:
			b.ProcessDue(ctx)
		case <-rescan.C:
			if err := b.Scan(ctx); err != nil {
				log.Printf("draw_backfill_scan_error err=%q", err)
			}
		}
	}
}
