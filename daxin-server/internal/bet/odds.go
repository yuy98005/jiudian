package bet

import (
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"sort"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

//go:embed odds_baseline.json
var oddsBaselineJSON []byte

type OddsRow struct {
	BetNo        int             `json:"betNo"`
	MarketTypeID int             `json:"marketTypeId"`
	Odds         decimal.Decimal `json:"odds"`
	IsPaused     int             `json:"isPaused"`
}

// OddsCatalog 是真实 GetBetData 蓝图提取的静态基线。后续管理端调赔上线时，
// 在 Lookup 前增加 DB override； baseline 仍作为回退与验收参照。
type OddsCatalog struct {
	byGameType map[int]map[int]OddsRow
}

func LoadOddsCatalog() (*OddsCatalog, error) {
	var raw map[string][]OddsRow
	if err := json.Unmarshal(oddsBaselineJSON, &raw); err != nil {
		return nil, err
	}
	catalog := &OddsCatalog{byGameType: make(map[int]map[int]OddsRow)}
	for typeText, rows := range raw {
		var gameType int
		if _, err := fmt.Sscanf(typeText, "%d", &gameType); err != nil {
			return nil, err
		}
		catalog.byGameType[gameType] = make(map[int]OddsRow, len(rows))
		for _, row := range rows {
			catalog.byGameType[gameType][row.BetNo] = row
		}
	}
	return catalog, nil
}

func (c *OddsCatalog) Lookup(gameID, betNo int) (OddsRow, bool) {
	gameType, ok := draw.GameType(gameID)
	if !ok {
		return OddsRow{}, false
	}
	row, ok := c.byGameType[gameType][betNo]
	return row, ok
}

func (c *OddsCatalog) Count(gameType int) int {
	return len(c.byGameType[gameType])
}

// Rows 返回该游戏类型的全部基线投注项，按 BetNo 排序，供批量报价使用。
func (c *OddsCatalog) Rows(gameType int) []OddsRow {
	rows := make([]OddsRow, 0, len(c.byGameType[gameType]))
	for _, row := range c.byGameType[gameType] {
		rows = append(rows, row)
	}
	sort.Slice(rows, func(i, j int) bool { return rows[i].BetNo < rows[j].BetNo })
	return rows
}

type gameOddsOverride struct {
	GameID    int             `gorm:"column:game_id;primaryKey"`
	BetNo     int             `gorm:"column:bet_no;primaryKey"`
	Odds      decimal.Decimal `gorm:"column:odds"`
	IsPaused  int16           `gorm:"column:is_paused"`
	UpdatedBy string          `gorm:"column:updated_by"`
}

func (gameOddsOverride) TableName() string { return "game_odds_overrides" }

// lookupEffectiveOdds 先读静态基线确认投注项存在，再应用 DB override。
// override 只影响当前事务快照，不回写基线。
func lookupEffectiveOdds(tx *gorm.DB, catalog *OddsCatalog, gameID, betNo int) (OddsRow, bool, error) {
	row, exists := catalog.Lookup(gameID, betNo)
	if !exists {
		return row, false, nil
	}
	var override gameOddsOverride
	err := tx.Where("game_id = ? AND bet_no = ?", gameID, betNo).First(&override).Error
	if err == nil {
		row.Odds = override.Odds
		row.IsPaused = int(override.IsPaused)
		return row, true, nil
	}
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return row, true, nil
	}
	return row, true, err
}
