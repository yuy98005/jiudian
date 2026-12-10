package bet

import (
	"context"
	"errors"
	"fmt"
	"log"
	"strconv"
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

// SettleDue 扫描已到开奖时刻的未结算注单。每笔注单独立事务；系统错误立即上抛，
// 宁可停止worker重试，也不能在资金链路中静默跳过。
func (s *SettlementService) SettleDue(ctx context.Context) (int, error) {
	candidates := make([]Bet, 0, 100)
	if err := s.db.WithContext(ctx).
		Where("settle_status = 0").
		Order("id").Limit(100).Find(&candidates).Error; err != nil {
		return 0, err
	}
	settled := 0
	nowUnix := s.now().Unix()
	for _, candidate := range candidates {
		drawTS, err := draw.PeriodDrawUnix(candidate.GameID, candidate.PeriodNo)
		if err != nil {
			return settled, fmt.Errorf("bet %d invalid period %s: %w", candidate.ID, candidate.PeriodNo, err)
		}
		if drawTS > nowUnix {
			continue
		}
		result, err := s.draw.Result(ctx, candidate.GameID, candidate.PeriodNo)
		if err != nil {
			// 官方未出号 / 待结算：跳过该笔，不阻塞后续期与后续注单。
			// 资金链路的系统错误仍立即上抛，宁可停 worker 重试也不静默跳过。
			var notReady *draw.OfficialNotReadyError
			if errors.As(err, &notReady) || errors.Is(err, draw.ErrPeriodNotDrawn) {
				log.Printf("settle skip bet %d period %s (draw not ready): %v", candidate.ID, candidate.PeriodNo, err)
				continue
			}
			return settled, fmt.Errorf("bet %d draw result: %w", candidate.ID, err)
		}
		event, err := s.settleOne(ctx, candidate.ID, result)
		if err != nil {
			return settled, err
		}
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
	return settled, nil
}

func moneyIsPositive(value decimal.Decimal) bool {
	return value.GreaterThan(decimal.Zero)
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
		if row.GameID != result.GameID || row.PeriodNo != result.PeriodNo {
			return fmt.Errorf("bet %d result mismatch", betID)
		}
		if !IsSupportedBet(row.GameID, row.BetNo) {
			return fmt.Errorf("bet %d unsupported market %d", betID, row.BetNo)
		}

		outcome := ResultForBet(row.GameID, row.BetNo, result.Numbers)
		total := row.TotalMoney
		profit := decimal.Zero
		payout := decimal.Zero
		statusText := "输"
		if len(row.CombinationItems) > 0 {
			wins := combinationWinCount(row.MarketTypeID, row.CombinationItems, result.Numbers)
			if wins > 0 {
				// 连码每个 ChildItems 子组合独立结算；BetMoney 是每组金额，TotalMoney 已按组合数扣款。
				payout = row.BetMoney.Mul(row.Odds).Mul(decimal.NewFromInt(int64(wins)))
				profit = payout.Sub(total)
				statusText = "赢"
			} else {
				profit = total.Neg()
			}
		} else {
			switch outcome {
			case ResultWin:
				multiplier := decimal.NewFromInt(int64(ResultPayoutMultiplier(row.GameID, row.BetNo, result.Numbers)))
				payout = total.Mul(row.Odds).Mul(multiplier)
				profit = payout.Sub(total)
				statusText = "赢"
			case ResultTie:
				payout = total
				statusText = "和"
			default:
				profit = total.Neg()
			}
		}
		water := total.Mul(row.WaterRate).Div(decimal.NewFromInt(100))
		netProfit := profit.Add(water)
		settleTime := s.now()

		// 分层分账（settlement-spec 2.2）：会员输赢净额 R = profit（不含退水），
		// 各级结果/退水/佣金差/赔率差写 bet_share_results，报表由此聚合。
		var shareRows []BetShare
		if err := tx.Where("bet_id = ?", row.ID).Find(&shareRows).Error; err != nil {
			return err
		}
		if len(shareRows) > 0 {
			shareResults := ComputeShareResults(row.ID, shareRows, total, profit, row.WaterRate, statusText == "赢")
			for i := range shareResults {
				if err := tx.Create(&shareResults[i]).Error; err != nil {
					return err
				}
			}
		}

		updates := map[string]any{
			"settle_status":    int16(1),
			"settle_time":      settleTime,
			"result_status":    statusText,
			"result_money":     payout,
			"profit_money":     profit,
			"water_money":      water,
			"net_profit_money": netProfit,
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
