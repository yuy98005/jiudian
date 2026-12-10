package bet

import (
	"errors"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// dealOddsResult 一次成交赔率解析的全部产物。
type dealOddsResult struct {
	Odds        decimal.Decimal
	Group       *BetItemSettingMap
	Matrix      *OddsMatrix // 该盘口格（限额/满水默认值来源）；矩阵缺格时为 nil
	IsPaused    int
	MarketTypeID int
}

// resolveDealOdds 解析投注项在会员盘口下的成交赔率。
// 优先级：人工 override（绝对值，过渡机制）> 矩阵（a_odds+gap[盘口]）> 静态基线（=A 盘）。
func resolveDealOdds(tx *gorm.DB, catalog *OddsCatalog, gameID, betNo, handicapID int) (*dealOddsResult, bool, error) {
	base, exists := catalog.Lookup(gameID, betNo)
	if !exists {
		return nil, false, nil
	}
	out := &dealOddsResult{Odds: base.Odds, MarketTypeID: base.MarketTypeID, IsPaused: base.IsPaused}
	group, err := lookupSettingGroup(tx, gameID, betNo)
	if err != nil {
		return nil, true, err
	}
	out.Group = group
	if group != nil {
		matrix, err := loadMatrixRow(tx, gameID, group.SettingMarketID, handicapID)
		if err != nil {
			return nil, true, err
		}
		if matrix != nil {
			out.Matrix = matrix
			out.Odds = matrix.AOdds.Add(matrix.Gap)
		}
	}
	var override gameOddsOverride
	err = tx.Where("game_id = ? AND bet_no = ?", gameID, betNo).First(&override).Error
	if err == nil {
		out.Odds = override.Odds
		out.IsPaused = int(override.IsPaused)
		return out, true, nil
	}
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return out, true, nil
	}
	return nil, true, err
}

// resolveBetLimit 账户限额：account_bet_limit 显式配置优先，缺省 = 矩阵组默认。
func resolveBetLimit(tx *gorm.DB, memberID int64, gameID, settingMarketID int, matrix *OddsMatrix) (minBet, maxBet, itemMax decimal.Decimal, err error) {
	if matrix != nil {
		minBet, maxBet, itemMax = matrix.OneBetMin, matrix.OneBetMax, matrix.OneItemMax
	}
	var row AccountBetLimit
	qerr := tx.Where("member_id = ? AND game_id = ? AND setting_market_id = ?", memberID, gameID, settingMarketID).
		First(&row).Error
	if qerr == nil {
		minBet, maxBet, itemMax = row.OneBetMin, row.OneBetMax, row.OneItemMax
		return minBet, maxBet, itemMax, nil
	}
	if errors.Is(qerr, gorm.ErrRecordNotFound) {
		return minBet, maxBet, itemMax, nil
	}
	return minBet, maxBet, itemMax, qerr
}
