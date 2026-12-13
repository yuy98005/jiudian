package bet

import (
	"errors"
	"fmt"
	"time"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// companyTotalHoldDefault 公司总占成（总控给公司）。用户兼总控/公司两角，内部拆分；
// 后续可入 site_settings。实时滚单证据：一级线 90 + 公司 5 + 总控 5。
var companyTotalHoldDefault = decimal.NewFromInt(95)

// loadMatrixRow 读 odds_matrix 一格。
func loadMatrixRow(tx *gorm.DB, gameID, settingMarketID, handicapID int) (*OddsMatrix, error) {
	var row OddsMatrix
	err := tx.Where("game_id = ? AND setting_market_id = ? AND handicap_id = ?", gameID, settingMarketID, handicapID).
		First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

// lookupSettingGroup 下注项 → 设置玩法组。
func lookupSettingGroup(tx *gorm.DB, gameID, betNo int) (*BetItemSettingMap, error) {
	var row BetItemSettingMap
	err := tx.Where("game_id = ? AND bet_no = ?", gameID, betNo).First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

// resolveWaterRate 账户线退水：account_water 显式配置优先，缺省 = 该格满水。
// [推断] 未配置时给满水（"C盘满水"会员实测存在；零水会员是显式下调的结果）。
func resolveWaterRate(tx *gorm.DB, memberID int64, gameID, settingMarketID, handicapID int, fullWater decimal.Decimal) (decimal.Decimal, error) {
	var row AccountWater
	err := tx.Where("member_id = ? AND game_id = ? AND setting_market_id = ? AND handicap_id = ?",
		memberID, gameID, settingMarketID, handicapID).First(&row).Error
	if err == nil {
		return row.WaterRate, nil
	}
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return fullWater, nil
	}
	return decimal.Zero, err
}

// loadLineTotal 线总占成：account_hold_line 优先，回退 legacy accounts.total_hold_rate（同为百分数）。
func loadLineTotal(tx *gorm.DB, memberID int64, legacy decimal.Decimal) (decimal.Decimal, error) {
	var row AccountHoldLine
	err := tx.Where("member_id = ? AND balance_group = ?", memberID, BalanceGroupAll).First(&row).Error
	if err == nil {
		return row.TotalHoldRate, nil
	}
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return legacy, nil
	}
	return decimal.Zero, err
}

// loadParentHold 上级在下级线上、本游戏吃的占成（生效时间制：取 ≤ now 的最新行）。
func loadParentHold(tx *gorm.DB, childMemberID int64, gameID int, now time.Time) (decimal.Decimal, error) {
	var row AccountParentHold
	// id DESC 并列裁决：同一 effective_from 多次写入时后写入者生效（版本语义确定性）。
	err := tx.Where("child_member_id = ? AND game_id = ? AND effective_from <= ?", childMemberID, gameID, now).
		Order("effective_from DESC, id DESC").Limit(1).First(&row).Error
	if err == nil {
		return row.ParentHoldRate, nil
	}
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return decimal.Zero, nil
	}
	return decimal.Zero, err
}

// loadShareChain 装配 ComputeShares 输入：会员 + 逐级上级直到一级(level 2)。
// 返回 chain、占余归公司标志。会员无上级（parent_id=0）时 chain 只有会员（直属公司）。
// 链断裂（存在上级但到不了一级）是配置错误，拒单好于错分账。
func loadShareChain(tx *gorm.DB, member accountMoneyRow, gameID, settingMarketID, handicapID int, dealOdds decimal.Decimal, now time.Time) ([]ShareNode, bool, error) {
	matrix, err := loadMatrixRow(tx, gameID, settingMarketID, handicapID)
	if err != nil {
		return nil, false, err
	}
	if matrix == nil {
		return nil, false, fmt.Errorf("odds_matrix 缺格 game=%d group=%d handicap=%d", gameID, settingMarketID, handicapID)
	}
	memberWater, err := resolveWaterRate(tx, member.MemberID, gameID, settingMarketID, handicapID, matrix.FullWater)
	if err != nil {
		return nil, false, err
	}
	chain := []ShareNode{{
		MemberID: member.MemberID, Level: LevelMember,
		WaterRate: memberWater, Odds: dealOdds,
	}}
	if member.ParentID == 0 {
		return chain, false, nil // 直属公司
	}

	companyHoldLeft := false
	childID := member.MemberID
	parentID := member.ParentID
	seen := map[int64]bool{member.MemberID: true}
	for parentID != 0 {
		if seen[parentID] {
			return nil, false, fmt.Errorf("账户链存在环 member=%d", member.MemberID)
		}
		seen[parentID] = true
		var parent accountMoneyRow
		if err := tx.Where("member_id = ?", parentID).First(&parent).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				return nil, false, fmt.Errorf("账户链断裂：上级 %d 不存在", parentID)
			}
			return nil, false, err
		}
		if parent.MemberLevel < 2 || parent.MemberLevel > 10 {
			return nil, false, fmt.Errorf("账户链断裂：上级 %d level=%d 非代理", parent.MemberID, parent.MemberLevel)
		}
		lineTotal, err := loadLineTotal(tx, parent.MemberID, parent.TotalHoldRate)
		if err != nil {
			return nil, false, err
		}
		holdOnChild, err := loadParentHold(tx, childID, gameID, now)
		if err != nil {
			return nil, false, err
		}
		water, err := resolveWaterRate(tx, parent.MemberID, gameID, settingMarketID, handicapID, matrix.FullWater)
		if err != nil {
			return nil, false, err
		}
		chain = append(chain, ShareNode{
			MemberID: parent.MemberID, Level: parent.MemberLevel,
			LineTotal: lineTotal, HoldOnChild: holdOnChild,
			WaterRate: water, Odds: dealOdds,
		})
		if parent.MemberLevel == LevelLv1 {
			companyHoldLeft = parentCompanyHoldLeft(tx, parent.MemberID)
			return chain, companyHoldLeft, nil
		}
		childID = parent.MemberID
		parentID = parent.ParentID
	}
	return nil, false, fmt.Errorf("账户链断裂：到不了一级代理 member=%d", member.MemberID)
}

// parentCompanyHoldLeft 一级账户的占余归开关（true=归公司 false=归一级，测试线实测归一级）。
func parentCompanyHoldLeft(tx *gorm.DB, memberID int64) bool {
	var flag bool
	if err := tx.Raw("SELECT company_hold_left FROM accounts WHERE member_id = ?", memberID).Scan(&flag).Error; err != nil {
		return false
	}
	return flag
}

// currentExposure 同期同项会员累计下注额。
func currentExposure(tx *gorm.DB, gameID int, periodNo string, betNo int, memberID int64) (decimal.Decimal, error) {
	var row ItemExposure
	err := tx.Where("game_id = ? AND period_no = ? AND bet_no = ? AND member_id = ?", gameID, periodNo, betNo, memberID).
		First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return decimal.Zero, nil
	}
	if err != nil {
		return decimal.Zero, err
	}
	return row.Amount, nil
}

// bumpExposure 下注成交后累计同期同项金额：会员本人 + 链上各级代理各一行（即时注单视图用）。
func bumpExposure(tx *gorm.DB, row *Bet, shares []BetShare) error {
	targets := []int64{row.MemberID}
	for _, s := range shares {
		if s.MemberID != 0 {
			targets = append(targets, s.MemberID)
		}
	}
	for _, id := range targets {
		if err := tx.Exec(`INSERT INTO item_exposure (game_id,period_no,bet_no,member_id,amount,updated_at)
			VALUES (?,?,?,?,?,now())
			ON CONFLICT (game_id,period_no,bet_no,member_id) DO UPDATE SET amount = item_exposure.amount + EXCLUDED.amount, updated_at = now()`,
			row.GameID, row.PeriodNo, row.BetNo, id, row.TotalMoney).Error; err != nil {
			return err
		}
	}
	return nil
}
