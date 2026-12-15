package bet

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type wayBetSetting struct {
	ID       int64
	MemberID int64
	GameID   int
	Kind     int
	Config   json.RawMessage `gorm:"type:jsonb"`
	Enabled  bool
	Revision int
}

func (wayBetSetting) TableName() string { return "waybet_settings" }

type wayBetProgress struct {
	BetNo     int
	Step      int
	LastBetID uint64
}

func wayBetDay(now time.Time) (time.Time, time.Time) {
	// Inferred: use the platform's existing 04:00 business date and attribute
	// net profit (including water) to the original bet date, not settlement time.
	local := now.In(platformLocation).Add(-4 * time.Hour)
	from := time.Date(local.Year(), local.Month(), local.Day(), 4, 0, 0, 0, platformLocation)
	return from, from.AddDate(0, 0, 1)
}

func wayBetProfit(db *gorm.DB, ids []int64, now time.Time) (map[int64]decimal.Decimal, error) {
	type total struct {
		SettingID int64
		Profit    decimal.Decimal
	}
	var rows []total
	start, end := wayBetDay(now)
	err := db.Raw(`SELECT w.setting_id, SUM(b.net_profit_money) AS profit
		FROM waybet_bets w JOIN bets b ON b.id = w.bet_id
		WHERE w.setting_id IN ? AND b.settle_status = 1 AND b.created_at >= ? AND b.created_at < ?
		GROUP BY w.setting_id`, ids, start, end).Scan(&rows).Error
	out := make(map[int64]decimal.Decimal, len(rows))
	for _, row := range rows {
		out[row.SettingID] = row.Profit
	}
	return out, err
}

// wayBetSteps consumes settled outcomes in placement order per BetNo while
// holding the plan lock. An unsettled predecessor leaves the step as-is
// until its outcome is known; it is never guessed as a loss.
func wayBetSteps(tx *gorm.DB, row wayBetSetting, c wayBetConfig, length int, targets []int) (map[int]wayBetProgress, error) {
	steps := make(map[int]wayBetProgress)
	if c.MoneyMode == 0 || len(targets) == 0 {
		return steps, nil
	}
	var progress []wayBetProgress
	if err := tx.Table("waybet_progress").Where("setting_id = ? AND bet_no IN ?", row.ID, targets).Find(&progress).Error; err != nil {
		return nil, err
	}
	for _, p := range progress {
		steps[p.BetNo] = p
	}
	type outcome struct {
		BetID        uint64
		BetNo        int
		SettleStatus int
		ResultStatus string
	}
	var outcomes []outcome
	if err := tx.Raw(`SELECT b.id AS bet_id, b.bet_no, b.settle_status, b.result_status
		FROM waybet_bets w JOIN bets b ON b.id = w.bet_id
		LEFT JOIN waybet_progress p ON p.setting_id = w.setting_id AND p.bet_no = b.bet_no
		WHERE w.setting_id = ? AND w.revision = ? AND b.bet_no IN ? AND b.id > COALESCE(p.last_bet_id, 0)
		ORDER BY b.id`, row.ID, row.Revision, targets).Scan(&outcomes).Error; err != nil {
		return nil, err
	}
	changed := make(map[int]bool)
	waiting := make(map[int]bool)
	for _, result := range outcomes {
		if waiting[result.BetNo] {
			continue
		}
		if result.SettleStatus == 0 {
			waiting[result.BetNo] = true
			continue
		}
		p := steps[result.BetNo]
		var status string
		switch result.ResultStatus {
		case "赢":
			status = ResultWin
		case "输":
			status = ResultLose
		default:
			status = ResultTie
		}
		p.Step = wayNextStep(p.Step, length, c.MoneyMode, c.MoneyReturnMode, status)
		p.LastBetID = result.BetID
		steps[result.BetNo], changed[result.BetNo] = p, true
	}
	for bn := range changed {
		p := steps[bn]
		if err := tx.Exec(`INSERT INTO waybet_progress(setting_id, bet_no, step, last_bet_id) VALUES (?, ?, ?, ?)
			ON CONFLICT (setting_id, bet_no) DO UPDATE SET step=EXCLUDED.step, last_bet_id=EXCLUDED.last_bet_id`,
			row.ID, bn, p.Step, p.LastBetID).Error; err != nil {
			return nil, err
		}
	}
	return steps, nil
}

func (s *Service) executeWayBet(ctx context.Context, candidate wayBetSetting, period *draw.Period, c wayBetConfig, targets []int) (int, error) {
	var placed int
	err := s.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		var row wayBetSetting
		err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("id = ? AND enabled AND deleted_at IS NULL", candidate.ID).Take(&row).Error
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil
		}
		if err != nil || row.Revision != candidate.Revision {
			return err
		}
		current, err := s.draw.CurrentPeriod(ctx, row.GameID)
		if err != nil || !s.wayBetOpen(current) || current.PeriodNo != period.PeriodNo {
			return err
		}

		claim := tx.Exec(`INSERT INTO waybet_periods(setting_id, period_no) VALUES (?, ?)
			ON CONFLICT DO NOTHING`, row.ID, period.PeriodNo)
		if claim.Error != nil || claim.RowsAffected == 0 {
			return claim.Error
		}
		if c.MaxWinMoney.IsPositive() || c.MaxLoseMoney.IsPositive() {
			profit, err := wayBetProfit(tx, []int64{row.ID}, s.now())
			if err != nil {
				return err
			}
			total := profit[row.ID]
			// Inferred: stop persistently on a settled threshold; never cancel existing bets.
			if c.MaxWinMoney.IsPositive() && total.GreaterThanOrEqual(c.MaxWinMoney) ||
				c.MaxLoseMoney.IsPositive() && total.LessThanOrEqual(c.MaxLoseMoney.Neg()) {
				return tx.Model(&wayBetSetting{}).Where("id = ?", row.ID).Update("enabled", false).Error
			}
		}
		ladder, err := c.ladder()
		if err != nil {
			return err
		}
		steps, err := wayBetSteps(tx, row, c, len(ladder), targets)
		if err != nil {
			return err
		}
		family, _ := draw.GameType(row.GameID)
		req := PlaceRequest{GameID: row.GameID, PeriodNo: period.PeriodNo}
		for _, bn := range targets {
			req.BetItems = append(req.BetItems, PlaceItem{BetNo: bn, BetMoney: ladder[steps[bn].Step], BetNoFullName: wayBetOrderName(family, bn)})
		}
		if len(req.BetItems) == 0 {
			return nil
		}
		out, err := s.placeInTx(ctx, tx, row.MemberID, req, true)
		if err != nil || out.Data == nil {
			return err
		}
		for _, item := range out.Data.BetItems {
			if item.BetID == 0 {
				continue
			}
			if err := tx.Exec(`INSERT INTO waybet_bets(bet_id, setting_id, period_no, revision) VALUES (?, ?, ?, ?)`,
				item.BetID, row.ID, period.PeriodNo, row.Revision).Error; err != nil {
				return err
			}
			placed++
		}
		return nil
	})
	if err != nil {
		return 0, err
	}
	return placed, nil
}

func (s *Service) wayBetOpen(p *draw.Period) bool {
	now := s.now()
	return p != nil && !p.IsClosed && now.Unix() >= p.PeriodStart && businessOpen(now)
}

// RunWayBets polls the same current-period source as DoBet. It never places
// historical orders after a restart or guesses an unavailable official draw.
func (s *Service) RunWayBets(ctx context.Context, interval time.Duration) {
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			if err := s.tickWayBets(ctx); err != nil {
				log.Printf("waybet tick: %v", err)
			}
		}
	}
}

func (s *Service) tickWayBets(ctx context.Context) error {
	if !businessOpen(s.now()) {
		return nil
	}
	var games []int
	if err := s.db.WithContext(ctx).Model(&wayBetSetting{}).Distinct("game_id").
		Where("enabled AND deleted_at IS NULL").Pluck("game_id", &games).Error; err != nil {
		return err
	}
	results := make(chan error, len(games))
	for _, gameID := range games {
		go func(gameID int) {
			p, err := s.draw.CurrentPeriod(ctx, gameID)
			if err == nil && s.wayBetOpen(p) {
				err = s.tickWayBetGame(ctx, gameID, p)
			}
			results <- err
		}(gameID)
	}
	var failures []error
	for range games {
		if err := <-results; err != nil {
			failures = append(failures, err)
		}
	}
	return errors.Join(failures...)
}

func (s *Service) tickWayBetGame(ctx context.Context, gameID int, p *draw.Period) error {
	var rows []wayBetSetting
	if err := s.db.WithContext(ctx).Where(`game_id = ? AND enabled AND deleted_at IS NULL AND NOT EXISTS
		(SELECT 1 FROM waybet_periods w WHERE w.setting_id = waybet_settings.id AND w.period_no = ?)`, gameID, p.PeriodNo).
		Order("CASE WHEN kind = 3 THEN 1 ELSE 0 END, kind, id").Find(&rows).Error; err != nil {
		return err
	}
	family, _ := draw.GameType(gameID)
	history := make([][]int, 0)
	prev := p.PrevNo
	var historyErr error
	var failures []error
	// A gap in official draw history must not stall the next scheduler tick.
	historyCtx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	for _, row := range rows {
		if s.now().Unix() >= p.CloseTime && p.CloseTime != 0 {
			break
		}
		c, err := decodeWayBet(row.Config)
		if err != nil {
			failures = append(failures, fmt.Errorf("setting %d: %w", row.ID, err))
			continue
		}
		depth := 0
		if row.Kind > 1 {
			depth = 1
		}
		if row.Kind == 3 {
			depth = int(c.MinLength)
			if c.LengthType == 1 {
				depth++
			} else if c.MaxFollowCount > 0 {
				// Inferred: cap bets at N consecutive qualifying lengths
				// even if a previous qualifying period was skipped.
				depth += int(c.MaxFollowCount)
			}
		}
		complete := func() bool {
			return len(history) >= depth || row.Kind == 3 && wayStreaksEnded(gameID, family, c, history)
		}
		for !complete() && historyErr == nil {
			result, err := s.draw.Result(historyCtx, gameID, prev)
			if err != nil || result == nil || len(result.Numbers) != [...]int{0, 10, 5, 8, 3}[family] {
				historyErr = err
				if historyErr == nil {
					historyErr = fmt.Errorf("invalid draw for game %d", gameID)
				}
				break
			}
			history = append(history, result.Numbers)
			prev, historyErr = draw.PreviousPeriodNo(gameID, prev)
		}
		if !complete() {
			var notReady *draw.OfficialNotReadyError
			if !errors.Is(historyErr, draw.ErrPeriodNotDrawn) && !errors.Is(historyErr, context.DeadlineExceeded) && !errors.As(historyErr, &notReady) {
				failures = append(failures, historyErr)
			}
			continue
		}
		if _, err := s.executeWayBet(ctx, row, p, c, wayTargets(gameID, family, row.Kind, c, history[:min(len(history), depth)])); err != nil {
			failures = append(failures, fmt.Errorf("setting %d: %w", row.ID, err))
		}
	}
	return errors.Join(failures...)
}
