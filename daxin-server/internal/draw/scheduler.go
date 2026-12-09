package draw

import (
	"context"
	"errors"
	"time"
)

// Broadcaster 由 internal/ws Hub 实现；draw 包不依赖具体 WebSocket 库。
type Broadcaster interface {
	Broadcast(gameID int, eventType string, data any)
}

// Scheduler 是 M2 的轻量期号调度器：逐游戏跟踪期号翻转，封盘/倒计时做周期 tick，
// 开奖时刻后物化并广播上一期结果。M3 引入人工开收盘命令时可演进为完整 actor。
type Scheduler struct {
	service      *Service
	broadcaster  Broadcaster
	interval     time.Duration
	lastPeriod   map[int]string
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
		if !seen {
			s.lastPeriod[gameID] = period.PeriodNo
			// 服务启动时先物化最近已到期结果，补齐停机/重启造成的第一期缺口。
			_, _ = s.service.Result(ctx, gameID, period.PrevNo)
			continue
		}
		if last == period.PeriodNo {
			continue
		}

		// 期号已翻转：当前期上一期就是最近开奖。若中途停机跨多期，也顺手物化最后观测期。
		if last != period.PrevNo {
			_, _ = s.service.Result(ctx, gameID, last)
		}
		result, err := s.service.Result(ctx, gameID, period.PrevNo)
		if err == nil && s.broadcaster != nil {
			s.broadcaster.Broadcast(gameID, "period_drawn", result)
		} else if err != nil && !errors.Is(err, ErrPeriodNotDrawn) {
			// 调度器暂无错误事件契约；错误保留在下一次 tick 重试，不静默修改状态。
			continue
		}
		s.lastPeriod[gameID] = period.PeriodNo
	}
}
