package bet

import (
	"context"
	"errors"
	"fmt"
	"log"
	"strconv"
	"sync"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type SettlementService struct {
	db          *gorm.DB
	draw        drawProvider
	now         func() time.Time
	broadcaster draw.Broadcaster
	scanMu      sync.Mutex
	scanAfterID uint64
}

// SetClock 注入测试时钟；生产 worker 仍使用实时时钟。
func (s *SettlementService) SetClock(now func() time.Time) {
	s.now = now
}

func NewSettlementService(db *gorm.DB, drawService drawProvider, broadcaster draw.Broadcaster) *SettlementService {
	return &SettlementService{db: db, draw: drawService, now: time.Now, broadcaster: broadcaster}
}

type balanceChangedEvent struct {
	MemberID int64
	BetID    uint64
	GameID   int
	PeriodNo string
	Balance  decimal.Decimal
}

var errMissingShareSnapshot = errors.New("missing bet_shares")

// SettleDue 扫描已到开奖时刻的未结算注单。每笔注单独立事务；系统错误立即上抛，
// 宁可停止worker重试，也不能在资金链路中静默跳过。
func (s *SettlementService) SettleDue(ctx context.Context) (int, error) {
	const batchSize = 100
	s.scanMu.Lock()
	defer s.scanMu.Unlock()

	candidates := make([]Bet, 0, batchSize)
	if err := s.db.WithContext(ctx).
		Where("settle_status = 0 AND id > ?", s.scanAfterID).
		Order("id").Limit(batchSize).Find(&candidates).Error; err != nil {
		return 0, err
	}
	settled := 0
	nowUnix := s.now().Unix()
	type periodKey struct {
		gameID   int
		periodNo string
	}
	results := make(map[periodKey]*draw.Result)
	for _, candidate := range candidates {
		drawTS, err := draw.PeriodDrawUnix(candidate.GameID, candidate.PeriodNo)
		if err != nil {
			return settled, fmt.Errorf("bet %d invalid period %s: %w", candidate.ID, candidate.PeriodNo, err)
		}
		if drawTS > nowUnix {
			s.scanAfterID = candidate.ID
			continue
		}
		key := periodKey{candidate.GameID, candidate.PeriodNo}
		result, checked := results[key]
		if !checked {
			result, err = s.draw.Result(ctx, candidate.GameID, candidate.PeriodNo)
			if err != nil {
				var notReady *draw.OfficialNotReadyError
				if !errors.As(err, &notReady) && !errors.Is(err, draw.ErrPeriodNotDrawn) {
					return settled, fmt.Errorf("bet %d draw result: %w", candidate.ID, err)
				}
				log.Printf("settle skip bet %d game %d period %s (draw not ready): %v", candidate.ID, candidate.GameID, candidate.PeriodNo, err)
				result = nil
			} else if result == nil {
				return settled, fmt.Errorf("bet %d draw result is empty", candidate.ID)
			}
			results[key] = result
		}
		if result == nil {
			s.scanAfterID = candidate.ID
			continue
		}
		event, err := s.settleOne(ctx, candidate.ID, result)
		if errors.Is(err, errMissingShareSnapshot) {
			log.Printf("settle blocked bet %d game %d period %s: %v", candidate.ID, candidate.GameID, candidate.PeriodNo, errMissingShareSnapshot)
			s.scanAfterID = candidate.ID
			continue
		}
		if err != nil {
			return settled, err
		}
		s.scanAfterID = candidate.ID
		if event != nil {
			settled++
			if s.broadcaster != nil {
				s.broadcaster.Broadcast(event.GameID, "balance_changed", map[string]any{
					"MemberId": event.MemberID,
					"BetId":    event.BetID,
					"PeriodNo": event.PeriodNo,
					"Balance":  event.Balance,
				})
			}
		}
	}
	// Rotate back to older pending bets after reaching the end of the queue.
	if len(candidates) < batchSize {
		s.scanAfterID = 0
	}
	return settled, nil
}

func moneyIsPositive(value decimal.Decimal) bool {
	return value.GreaterThan(decimal.Zero)
}

type settlementAmounts struct {
	status                           string
	payout, profit, water, netProfit decimal.Decimal
}

// calculateSettlement prices a draw against the original bet terms without writing state.
func calculateSettlement(row Bet, result *draw.Result) (settlementAmounts, error) {
	if result == nil || row.GameID != result.GameID || row.PeriodNo != result.PeriodNo {
		return settlementAmounts{}, fmt.Errorf("bet %d result mismatch", row.ID)
	}
	if !IsSupportedBet(row.GameID, row.BetNo) {
		return settlementAmounts{}, fmt.Errorf("bet %d unsupported market %d", row.ID, row.BetNo)
	}
	total := row.TotalMoney
	payout, status := decimal.Zero, "输"
	if len(row.CombinationItems) > 0 {
		// Combination stakes are per winning child; TotalMoney covers all children.
		if wins := combinationWinCount(row.MarketTypeID, row.CombinationItems, result.Numbers); wins > 0 {
			payout = row.BetMoney.Mul(row.Odds).Mul(decimal.NewFromInt(int64(wins)))
			status = "赢"
		}
	} else {
		switch ResultForBet(row.GameID, row.BetNo, result.Numbers) {
		case ResultWin:
			multiplier := decimal.NewFromInt(int64(ResultPayoutMultiplier(row.GameID, row.BetNo, result.Numbers)))
			payout, status = total.Mul(row.Odds).Mul(multiplier), "赢"
		case ResultTie:
			payout, status = total, "和"
		}
	}
	profit := payout.Sub(total)
	water := total.Mul(row.WaterRate).Div(hundredDec)
	return settlementAmounts{status: status, payout: payout, profit: profit, water: water, netProfit: profit.Add(water)}, nil
}

// settleOne 单注结算事务：锁注单→计算输赢/退水→更新注单→锁账户→入账→写流水。
func (s *SettlementService) settleOne(ctx context.Context, betID uint64, result *draw.Result) (*balanceChangedEvent, error) {
	var event *balanceChangedEvent
	err := s.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		var row Bet
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("id = ?", betID).First(&row).Error; err != nil {
			return err
		}
		if row.SettleStatus != 0 {
			return nil
		}
		amounts, err := calculateSettlement(row, result)
		if err != nil {
			return err
		}
		payout, profit, water := amounts.payout, amounts.profit, amounts.water
		settleTime := s.now()

		// 分层分账（settlement-spec 2.2）：会员输赢净额 R = profit（不含退水），
		// 各级结果/退水/佣金差/赔率差写 bet_share_results，报表由此聚合。
		var shareRows []BetShare
		if err := tx.Where("bet_id = ?", row.ID).Find(&shareRows).Error; err != nil {
			return err
		}
		if len(shareRows) == 0 {
			return errMissingShareSnapshot
		}
		shareResults := ComputeShareResults(row.ID, shareRows, row.TotalMoney, profit, row.WaterRate, amounts.status == "赢")
		for i := range shareResults {
			if err := tx.Create(&shareResults[i]).Error; err != nil {
				return err
			}
		}

		updates := map[string]any{
			"settle_status":    int16(1),
			"settle_time":      settleTime,
			"result_status":    amounts.status,
			"result_money":     payout,
			"profit_money":     profit,
			"water_money":      water,
			"net_profit_money": amounts.netProfit,
			"updated_at":       time.Now(),
		}
		if err := tx.Model(&Bet{}).Where("id = ?", row.ID).Updates(updates).Error; err != nil {
			return err
		}

		var account accountMoneyRow
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("member_id = ?", row.MemberID).First(&account).Error; err != nil {
			return err
		}
		runningBalance := account.Balance
		logs := make([]balanceLog, 0, 2)
		refID := strconv.FormatUint(row.ID, 10)
		if moneyIsPositive(payout) {
			runningBalance = runningBalance.Add(payout)
			logs = append(logs, balanceLog{
				MemberID:     row.MemberID,
				ChangeType:   "payout",
				Amount:       payout,
				BalanceAfter: runningBalance,
				RefID:        refID,
				Remark:       fmt.Sprintf("派彩 %s 期 %d", row.PeriodNo, row.BetNo),
			})
		}
		if moneyIsPositive(water) {
			runningBalance = runningBalance.Add(water)
			logs = append(logs, balanceLog{
				MemberID:     row.MemberID,
				ChangeType:   "water",
				Amount:       water,
				BalanceAfter: runningBalance,
				RefID:        refID,
				Remark:       fmt.Sprintf("退水 %s 期 %d", row.PeriodNo, row.BetNo),
			})
		}
		if len(logs) > 0 {
			if err := tx.Model(&accountMoneyRow{}).
				Where("member_id = ?", row.MemberID).
				Updates(map[string]any{"balance": runningBalance, "updated_at": time.Now()}).Error; err != nil {
				return err
			}
			for i := range logs {
				if err := tx.Create(&logs[i]).Error; err != nil {
					return err
				}
			}
		}
		event = &balanceChangedEvent{
			MemberID: row.MemberID,
			BetID:    row.ID,
			GameID:   row.GameID,
			PeriodNo: row.PeriodNo,
			Balance:  runningBalance,
		}
		return nil
	})
	if err != nil {
		return nil, err
	}
	return event, nil
}

// Run 是 M3 的轻量结算 worker；后续可迁移到 Asynq/actor 命令而不改事务核心。
func (s *SettlementService) runSettleDueSafely(ctx context.Context) {
	defer func() {
		if r := recover(); r != nil {
			log.Printf("settle due panic recovered: %v", r)
		}
	}()
	if _, err := s.SettleDue(ctx); err != nil {
		log.Printf("settle due failed: %v", err)
	}
}

func (s *SettlementService) Run(ctx context.Context, interval time.Duration) {
	if interval <= 0 {
		interval = time.Second
	}
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		s.runSettleDueSafely(ctx)
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}
