package bet

import (
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 成交赔率解析（settlement-spec 1.3）：
//   成交赔率 = 设置玩法组 A 盘赔率 + Gap[会员盘口] + 人工调赔增量（Q1 待查，现沿 override 绝对值过渡）
// 实测：C 盘会员 121 项全部吻合（capture-evidence/line-member-odds-20261210）。

// lookupMatrixOdds 返回该盘口下某投注项的成交基础赔率与所属设置玩法组。
// 矩阵缺格时回退静态基线（= A 盘赔率，635 项已验证一致），保证过渡期内行为不变。
func lookupMatrixOdds(tx *gorm.DB, catalog *OddsCatalog, gameID, betNo, handicapID int) (decimal.Decimal, *BetItemSettingMap, bool, error) {
	base, exists := catalog.Lookup(gameID, betNo)
	if !exists {
		return decimal.Zero, nil, false, nil
	}
	if handicapID < 1 || handicapID > 9 {
		handicapID = 1
	}
	group, err := lookupSettingGroup(tx, gameID, betNo)
	if err != nil {
		return decimal.Zero, nil, true, err
	}
	if group == nil {
		return base.Odds, nil, true, nil // 无映射（不应发生），回退基线
	}
	matrix, err := loadMatrixRow(tx, gameID, group.SettingMarketID, handicapID)
	if err != nil {
		return decimal.Zero, nil, true, err
	}
	if matrix == nil {
		return base.Odds, group, true, nil
	}
	return matrix.AOdds.Add(matrix.Gap), group, true, nil
}
