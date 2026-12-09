package bet

import (
	"encoding/json"
	"errors"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

type financeRateRule struct {
	ID           int64               `gorm:"column:id;primaryKey"`
	MemberID     int64               `gorm:"column:member_id"`
	GameType     int16               `gorm:"column:game_type"`
	MarketTypeID int                 `gorm:"column:market_type_id"`
	HandicapID   int                 `gorm:"column:handicap_id"`
	WaterRate    decimal.Decimal     `gorm:"column:water_rate"`
	OddsGap      decimal.NullDecimal `gorm:"column:odds_gap"`
}

func (financeRateRule) TableName() string { return "finance_rate_rules" }

type financeChainEntry struct {
	Level        int             `json:"Level"`
	MemberID     int64           `json:"MemberId"`
	Account      string          `json:"Account"`
	HoldRate     decimal.Decimal `json:"HoldRate"`
	WaterRate    decimal.Decimal `json:"WaterRate"`
	OddsGap      any             `json:"OddsGap"`
	HandicapID   int             `json:"HandicapId"`
	MarketTypeID int             `json:"MarketTypeId"`
}

type financeSnapshot struct {
	MemberID         int64               `json:"MemberId"`
	HandicapID       int                 `json:"HandicapId"`
	MarketTypeID     int                 `json:"MarketTypeId"`
	MemberWaterRate  decimal.Decimal     `json:"MemberReturnWaterRate"`
	MemberOddsGap    any                 `json:"MemberOddsGap"`
	Chain            []financeChainEntry `json:"Chain"`
	EvidenceBaseline string              `json:"EvidenceBaseline"`
}

func lookupFinanceRule(tx *gorm.DB, memberID int64, gameType int, marketTypeID int, handicapID int) (*financeRateRule, error) {
	candidates := []int64{memberID, 0}
	for _, ownerID := range candidates {
		var row financeRateRule
		err := tx.Where("member_id = ? AND game_type = ? AND handicap_id = ? AND market_type_id IN (?, 0)",
			ownerID, gameType, handicapID, marketTypeID).
			Order("market_type_id DESC").Limit(1).First(&row).Error
		if err == nil {
			return &row, nil
		}
		if !errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, err
		}
	}
	return nil, nil
}

func decimalOrNil(value decimal.NullDecimal) any {
	if value.Valid {
		return value.Decimal
	}
	return nil
}

// resolveFinanceSnapshot 固化下注时刻的退水/占成/赔率差参数。
// 全局矩阵来自真实 GetMemberQuickLimitWater；账号级覆盖表结构已就位，后续管理端写入即可生效。
func resolveFinanceSnapshot(tx *gorm.DB, member accountMoneyRow, gameID int, marketTypeID int, handicapID int) (decimal.Decimal, json.RawMessage, error) {
	gameType, ok := draw.GameType(gameID)
	if !ok {
		return decimal.Zero, nil, errors.New("unknown game")
	}
	if handicapID < 1 || handicapID > 9 {
		handicapID = 1
	}
	rule, err := lookupFinanceRule(tx, member.MemberID, gameType, marketTypeID, handicapID)
	if err != nil {
		return decimal.Zero, nil, err
	}
	memberRate := decimal.RequireFromString(defaultWaterRate)
	var memberGap any
	if rule != nil {
		memberRate = rule.WaterRate
		memberGap = decimalOrNil(rule.OddsGap)
	}

	snapshot := financeSnapshot{
		MemberID: member.MemberID, HandicapID: handicapID, MarketTypeID: marketTypeID,
		MemberWaterRate: memberRate, MemberOddsGap: memberGap,
		Chain:            make([]financeChainEntry, 0, 9),
		EvidenceBaseline: "GetMemberQuickLimitWater-20261208",
	}

	seen := map[int64]bool{member.MemberID: true}
	parentID := member.ParentID
	for parentID != 0 && len(snapshot.Chain) < 9 {
		if seen[parentID] {
			break
		}
		seen[parentID] = true
		var parent accountMoneyRow
		if err := tx.Where("member_id = ?", parentID).First(&parent).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				break
			}
			return decimal.Zero, nil, err
		}
		parentRule, err := lookupFinanceRule(tx, parent.MemberID, gameType, marketTypeID, handicapID)
		if err != nil {
			return decimal.Zero, nil, err
		}
		parentWater := memberRate // 无显式配置时继承下级，不伪造退水差。
		var parentGap any
		if parentRule != nil {
			parentWater = parentRule.WaterRate
			parentGap = decimalOrNil(parentRule.OddsGap)
		}
		if parent.MemberLevel >= 2 && parent.MemberLevel <= 10 {
			snapshot.Chain = append(snapshot.Chain, financeChainEntry{
				Level: parent.MemberLevel, MemberID: parent.MemberID, Account: parent.Account,
				HoldRate: parent.TotalHoldRate, WaterRate: parentWater, OddsGap: parentGap,
				HandicapID: handicapID, MarketTypeID: marketTypeID,
			})
		}
		parentID = parent.ParentID
	}
	raw, err := json.Marshal(snapshot)
	if err != nil {
		return decimal.Zero, nil, err
	}
	return memberRate, json.RawMessage(raw), nil
}
