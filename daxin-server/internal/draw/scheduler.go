package draw

import (
	"context"
	"errors"
	"log"
	"time"
)

// Broadcaster 由 internal/ws Hub 实现；draw 包不依赖具体 WebSocket 库。
type Broadcaster interface {
	Broadcast(gameID int, eventType string, data any)
}

const (
	drawLatestRetry  = 2 * time.Second
	drawHistoryRetry = 30 * time.Second
	drawAlertGrace   = 30 * time.Second
	drawRetryHorizon = 24 * time.Hour
)

type pendingDraw struct {
	firstFailure time.Time
	nextRetry    time.Time
	alerted      bool
}

// Scheduler 是 M2 的轻量期号调度器：逐游戏跟踪期号翻转，封盘/倒计时做周期 tick，
// 开奖时刻后物化并广播上一期结果。M3 引入人工开收盘命令时可演进为完整 actor。
type Scheduler struct {
	service      *Service
	broadcaster  Broadcaster
	interval     time.Duration
	lastPeriod   map[int]string
	pending      map[int]map[string]pendingDraw
	controlStore ControlStore
	commands     chan ControlCommand
}

func NewScheduler(service *Service, broadcaster Broadcaster, interval time.Duration) *Scheduler {
	if interval <= 0 {
		interval = time.Second
	}
	return &Scheduler{
		service:     service,
		broadcaster: broadcaster,
		interval:    interval,
		lastPeriod:  make(map[int]string),
		pending:     make(map[int]map[string]pendingDraw),
		commands:    make(chan ControlCommand, 32),
	}
}

func (s *Scheduler) Run(ctx context.Context) {
	s.Tick(ctx)
	ticker := time.NewTicker(s.interval)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case command := <-s.commands:
			s.executeControl(ctx, command)
		case <-ticker.C:
			s.Tick(ctx)
		}
	}
}

// AttachControlStore 启用人工开收盘 actor 命令。命令只由 Run 单 goroutine 消费并持久化。
func (s *Scheduler) AttachControlStore(store ControlStore) {
	s.controlStore = store
}

func (s *Scheduler) executeControl(ctx context.Context, command ControlCommand) {
	if s.controlStore == nil {
		command.Reply <- errors.New("control store not configured")
		return
	}
	row, err := s.controlStore.Set(ctx, command.GameID, command.Open, command.Actor, command.Reason)
	if err == nil && s.broadcaster != nil {
		s.broadcaster.Broadcast(command.GameID, "game_control_changed", row)
	}
	command.Reply <- err
}

// ControlGame 发送人工开/收盘命令并等待 actor 执行结果。
func (s *Scheduler) ControlGame(ctx context.Context, gameID int, open bool, actor string, reason string) error {
	if _, ok := GameType(gameID); !ok {
		return ErrUnknownGame
	}
	reply := make(chan error, 1)
	select {
	case s.commands <- ControlCommand{GameID: gameID, Open: open, Actor: actor, Reason: reason, Reply: reply}:
	case <-ctx.Done():
		return ctx.Err()
	}
	select {
	case err := <-reply:
		return err
	case <-ctx.Done():
		return ctx.Err()
	}
}

func (s *Scheduler) Tick(ctx context.Context) {
	for _, gameID := range GameIDs() {
		period, err := s.service.CurrentPeriod(ctx, gameID)
		if err != nil {
			continue
		}
		if s.broadcaster != nil {
			s.broadcaster.Broadcast(gameID, "period_tick", period)
		}

		last, seen := s.lastPeriod[gameID]
		if !seen || last != period.PeriodNo {
			s.lastPeriod[gameID] = period.PeriodNo
			now := s.service.now()
			s.checkScheduledDraw(ctx, gameID, period.PrevNo, now, true, seen)
			if seen && last != period.PrevNo {
				// Queue the last observed period without spending the latest period's fetch slot.
				s.queueScheduledDraw(gameID, last, now)
			}
			continue
		}
		s.retryScheduledDraw(ctx, gameID, period.PrevNo, s.service.now())
	}
}

func (s *Scheduler) queueScheduledDraw(gameID int, periodNo string, now time.Time) {
	if s.pending[gameID] == nil {
		s.pending[gameID] = make(map[string]pendingDraw)
	}
	if _, exists := s.pending[gameID][periodNo]; !exists {
		s.pending[gameID][periodNo] = pendingDraw{nextRetry: now}
	}
}

func (s *Scheduler) retryScheduledDraw(ctx context.Context, gameID int, latest string, now time.Time) {
	var selected string
	var due time.Time
	for periodNo, item := range s.pending[gameID] {
		if !item.firstFailure.IsZero() && now.Sub(item.firstFailure) >= drawRetryHorizon {
			log.Printf("draw_retry_expired game_id=%d period_no=%s", gameID, periodNo)
			delete(s.pending[gameID], periodNo)
			continue
		}
		if item.nextRetry.After(now) {
			continue
		}
		if selected == "" || item.nextRetry.Before(due) || (item.nextRetry.Equal(due) && periodNo < selected) {
			selected, due = periodNo, item.nextRetry
		}
	}
	if selected != "" {
		isLatest := selected == latest
		s.checkScheduledDraw(ctx, gameID, selected, now, isLatest, isLatest)
	}
}

func (s *Scheduler) checkScheduledDraw(ctx context.Context, gameID int, periodNo string, now time.Time, latest, broadcast bool) {
	result, err := s.service.Result(ctx, gameID, periodNo)
	item := s.pending[gameID][periodNo]
	if err == nil {
		delete(s.pending[gameID], periodNo)
		if item.alerted {
			log.Printf("draw_recovered game_id=%d period_no=%s source=%s", gameID, periodNo, result.Source)
		}
		if broadcast && s.broadcaster != nil {
			s.broadcaster.Broadcast(gameID, "period_drawn", result)
		}
		return
	}
	if ctx.Err() != nil {
		return
	}
	s.queueScheduledDraw(gameID, periodNo, now)
	delay := drawHistoryRetry
	if latest {
		delay = drawLatestRetry
	}
	item.nextRetry = now.Add(delay)
	var notReady *OfficialNotReadyError
	if !errors.Is(err, ErrPeriodNotDrawn) && !(errors.As(err, &notReady) && notReady.Latest == "rate-limited") {
		if item.firstFailure.IsZero() {
			item.firstFailure = now
		} else if !item.alerted && now.Sub(item.firstFailure) >= drawAlertGrace {
			log.Printf("draw_missing game_id=%d period_no=%s", gameID, periodNo)
			item.alerted = true
		}
	}
	s.pending[gameID][periodNo] = item
}
