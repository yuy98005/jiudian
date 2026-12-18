package bet

import (
	"context"
	"errors"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// Only a verified member bridge can opt into the DB read policy.
// Legacy service callers and anonymous quotes retain the baseline fallback.
type quoteScope struct {
	handicapID int
	goSource   func() bool
}

func (q quoteScope) pauseMissing(gameID, betNo int, configured bool) bool {
	return !configured && q.goSource != nil && IsSupportedBet(gameID, betNo) && q.goSource()
}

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
	return s.quote(ctx, gameID, betNo, quoteScope{handicapID: handicapID})
}

func (s *Service) quote(ctx context.Context, gameID, betNo int, scope quoteScope) (*QuoteOutcome, error) {
	handicapID := scope.handicapID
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
	marketID, member := s.odds.quoteMarkets[gameID][betNo]
	if !member {
		return &QuoteOutcome{Status: 2, Message: "投注项不存在"}, nil
	}
	deal, exists, err := resolveDealOdds(s.db.WithContext(ctx), s.odds, gameID, betNo, handicapID)
	if err != nil {
		return nil, err
	}
	if !exists || deal == nil {
		return &QuoteOutcome{Status: 2, Message: "投注项不存在"}, nil
	}
	deal.MarketTypeID = marketID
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
	if scope.pauseMissing(gameID, betNo, deal.Group != nil && deal.Matrix != nil) {
		deal.IsPaused = 1
	}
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

// QuoteRow 批量报价中的单个投注项。
type QuoteRow struct {
	BetNo        int             `json:"BetNo"`
	MarketTypeID int             `json:"MarketTypeId"`
	Odds         decimal.Decimal `json:"Odds"`
	IsPaused     int             `json:"IsPaused"`
}

// QuotesData 是整局下注页的一次性权威报价，避免前端逐项请求。
type QuotesData struct {
	GameID       int        `json:"GameId"`
	PeriodNo     string     `json:"PeriodNo"`
	PrevNo       string     `json:"PrevNo"`
	CloseCD      int        `json:"CloseCd"`
	DrawCD       int        `json:"DrawCd"`
	HandicapID   int        `json:"HandicapId"`
	PeriodClosed bool       `json:"PeriodClosed"`
	GameClosed   bool       `json:"GameClosed"`
	BusinessOpen bool       `json:"BusinessOpen"`
	QuotedAt     string     `json:"QuotedAt"`
	Rows         []QuoteRow `json:"Rows"`
}

// Quotes 批量返回与 Place 同源的期号、成交赔率和停押状态。
// 用四次批量查询代替逐项解析，避免整页报价产生数百次数据库往返。
func (s *Service) Quotes(ctx context.Context, gameID, handicapID int) (*QuotesData, error) {
	return s.quotes(ctx, gameID, quoteScope{handicapID: handicapID})
}

func (s *Service) quotes(ctx context.Context, gameID int, scope quoteScope) (*QuotesData, error) {
	handicapID := scope.handicapID
	gameType, ok := draw.GameType(gameID)
	if !ok {
		return nil, errors.New("未知游戏")
	}
	if handicapID < 1 || handicapID > 9 {
		handicapID = 1
	}
	period, err := s.draw.CurrentPeriod(ctx, gameID)
	if err != nil {
		return nil, err
	}
	db := s.db.WithContext(ctx)
	var control draw.GameControl
	controlErr := db.Where("game_id = ?", gameID).First(&control).Error
	if controlErr != nil && !errors.Is(controlErr, gorm.ErrRecordNotFound) {
		return nil, controlErr
	}
	var pausedMarkets []int
	if err := db.Table("game_market_controls").Where("game_id = ? AND is_paused", gameID).
		Pluck("market_type_id", &pausedMarkets).Error; err != nil {
		return nil, err
	}
	paused := make(map[int]bool, len(pausedMarkets))
	for _, market := range pausedMarkets {
		paused[market] = true
	}
	var overrides []gameOddsOverride
	if err := db.Where("game_id = ?", gameID).Find(&overrides).Error; err != nil {
		return nil, err
	}
	overrideByBet := make(map[int]gameOddsOverride, len(overrides))
	for _, row := range overrides {
		overrideByBet[row.BetNo] = row
	}
	var settingRows []BetItemSettingMap
	if err := db.Where("game_id = ?", gameID).Find(&settingRows).Error; err != nil {
		return nil, err
	}
	settingByBet := make(map[int]int, len(settingRows))
	for _, row := range settingRows {
		settingByBet[row.BetNo] = row.SettingMarketID
	}
	var matrixRows []OddsMatrix
	if err := db.Where("game_id = ? AND handicap_id = ?", gameID, handicapID).Find(&matrixRows).Error; err != nil {
		return nil, err
	}
	matrixBySetting := make(map[int]OddsMatrix, len(matrixRows))
	for _, row := range matrixRows {
		matrixBySetting[row.SettingMarketID] = row
	}
	now := s.now()
	open := businessOpen(now)
	gameClosed := controlErr == nil && !control.IsOpen
	base := s.odds.Rows(gameType)
	rows := make([]QuoteRow, 0, len(base))
	for _, item := range base {
		marketID, member := s.odds.quoteMarkets[gameID][item.BetNo]
		if !member {
			continue
		}
		item.MarketTypeID = marketID
		odds := item.Odds
		setting, mapped := settingByBet[item.BetNo]
		matrix, hasCell := matrixBySetting[setting]
		if hasCell {
			odds = matrix.AOdds.Add(matrix.Gap)
		}
		isPaused := item.IsPaused
		if override, ok := overrideByBet[item.BetNo]; ok {
			odds = override.Odds
			isPaused = int(override.IsPaused)
		}
		// Apply after overrides: an absolute price cannot supply missing limits or shares.
		if paused[item.MarketTypeID] || scope.pauseMissing(gameID, item.BetNo, mapped && hasCell) {
			isPaused = 1
		}
		if !open || period.IsClosed || gameClosed {
			isPaused = 1
		}
		rows = append(rows, QuoteRow{BetNo: item.BetNo, MarketTypeID: item.MarketTypeID,
			Odds: odds, IsPaused: isPaused})
	}
	return &QuotesData{
		GameID: gameID, PeriodNo: period.PeriodNo, PrevNo: period.PrevNo,
		CloseCD: period.CloseCD, DrawCD: period.DrawCD, HandicapID: handicapID,
		PeriodClosed: period.IsClosed, GameClosed: gameClosed, BusinessOpen: open,
		QuotedAt: now.Format(time.DateTime), Rows: rows,
	}, nil
}
