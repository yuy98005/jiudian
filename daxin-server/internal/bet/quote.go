package bet

import (
	"context"
	"errors"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// QuoteData 是下注页可读的权威报价：期号、成交赔率、停押与封盘状态。
// 与 Place 使用同一批判定函数，避免展示赔率与接单赔率来自不同来源。
type QuoteData struct {
	GameID       int             `json:"GameId"`
	PeriodNo     string          `json:"PeriodNo"`
	PrevNo       string          `json:"PrevNo"`
	BetNo        int             `json:"BetNo"`
	HandicapID   int             `json:"HandicapId"`
	Odds         decimal.Decimal `json:"Odds"`
	MarketTypeID int             `json:"MarketTypeId"`
	IsPaused     int             `json:"IsPaused"`
	CloseCD      int             `json:"CloseCd"`
	DrawCD       int             `json:"DrawCd"`
	Acceptable   bool            `json:"Acceptable"`
	Reason       string          `json:"Reason"`
	QuotedAt     string          `json:"QuotedAt"`
}

type QuoteOutcome struct {
	Status  int
	Message string
	Data    *QuoteData
}

func (s *Service) Quote(ctx context.Context, gameID, betNo, handicapID int) (*QuoteOutcome, error) {
	if gameID == 0 || betNo == 0 {
		return &QuoteOutcome{Status: 2, Message: "投注参数错误"}, nil
	}
	if handicapID < 1 || handicapID > 9 {
		handicapID = 1
	}
	period, err := s.draw.CurrentPeriod(ctx, gameID)
	if err != nil {
		return &QuoteOutcome{Status: 2, Message: "游戏参数错误"}, nil
	}
	deal, exists, err := resolveDealOdds(s.db.WithContext(ctx), s.odds, gameID, betNo, handicapID)
	if err != nil {
		return nil, err
	}
	if !exists || deal == nil {
		return &QuoteOutcome{Status: 2, Message: "投注项不存在"}, nil
	}
	var control draw.GameControl
	controlErr := s.db.WithContext(ctx).Where("game_id = ?", gameID).First(&control).Error
	if controlErr != nil && !errors.Is(controlErr, gorm.ErrRecordNotFound) {
		return nil, controlErr
	}
	var pausedMarkets []int
	if err := s.db.WithContext(ctx).Table("game_market_controls").
		Where("game_id = ? AND is_paused", gameID).Pluck("market_type_id", &pausedMarkets).Error; err != nil {
		return nil, err
	}
	marketPaused := false
	for _, market := range pausedMarkets {
		if market == deal.MarketTypeID {
			marketPaused = true
		}
	}
	now := s.now()
	reason := ""
	switch {
	case !IsSupportedBet(gameID, betNo):
		reason = "该玩法暂未接入后端结算"
	case !businessOpen(now):
		reason = "休市中，停止投注"
	case period.IsClosed:
		reason = "已封盘，停止投注"
	case controlErr == nil && !control.IsOpen:
		reason = "该游戏已人工收盘，停止投注"
	case deal.IsPaused != 0 || marketPaused:
		reason = "该投注项已停押"
	}
	return &QuoteOutcome{Status: 1, Data: &QuoteData{
		GameID:       gameID,
		PeriodNo:     period.PeriodNo,
		PrevNo:       period.PrevNo,
		BetNo:        betNo,
		HandicapID:   handicapID,
		Odds:         deal.Odds,
		MarketTypeID: deal.MarketTypeID,
		IsPaused:     deal.IsPaused,
		CloseCD:      period.CloseCD,
		DrawCD:       period.DrawCD,
		Acceptable:   reason == "",
		Reason:       reason,
		QuotedAt:     now.Format(time.DateTime),
	}}, nil
}
