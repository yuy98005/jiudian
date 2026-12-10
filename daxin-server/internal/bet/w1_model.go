package bet

import (
	"time"

	"github.com/shopspring/decimal"
)

// W1 数据模型（docs/design/w1-data-model.md）。率值一律百分数（50 = 50%，0.865 = 0.865%）。

// OddsMatrix 设置玩法组 × 盘口逐格（总控层源头）。盘口赔率 = a_odds + gap。
type OddsMatrix struct {
	GameID          int             `gorm:"column:game_id;primaryKey"`
	SettingMarketID int             `gorm:"column:setting_market_id;primaryKey"`
	HandicapID      int             `gorm:"column:handicap_id;primaryKey"`
	GroupName       string          `gorm:"column:group_name"`
	AOdds           decimal.Decimal `gorm:"column:a_odds"`
	Gap             decimal.Decimal `gorm:"column:gap"`
	FullWater       decimal.Decimal `gorm:"column:full_water"`
	MaxOdds         decimal.Decimal `gorm:"column:max_odds"`
	BackendMaxOdds  decimal.Decimal `gorm:"column:backend_max_odds"`
	OneBetMin       decimal.Decimal `gorm:"column:one_bet_min"`
	OneBetMax       decimal.Decimal `gorm:"column:one_bet_max"`
	OneItemMax      decimal.Decimal `gorm:"column:one_item_max"`
	UpdatedBy       string          `gorm:"column:updated_by"`
	UpdatedAt       time.Time       `gorm:"column:updated_at"`
}

func (OddsMatrix) TableName() string { return "odds_matrix" }

// BetItemSettingMap 下注玩法 → 设置玩法组映射。
type BetItemSettingMap struct {
	GameID          int    `gorm:"column:game_id;primaryKey"`
	BetNo           int    `gorm:"column:bet_no;primaryKey"`
	BetMarketID     int    `gorm:"column:bet_market_id"`
	BetMarketName   string `gorm:"column:bet_market_name"`
	ItemName        string `gorm:"column:item_name"`
	SettingMarketID int    `gorm:"column:setting_market_id"`
}

func (BetItemSettingMap) TableName() string { return "bet_item_setting_map" }

// AccountWater 账户退水：账户 × 游戏 × 设置玩法组 × 盘口。
type AccountWater struct {
	MemberID        int64           `gorm:"column:member_id;primaryKey"`
	GameID          int             `gorm:"column:game_id;primaryKey"`
	SettingMarketID int             `gorm:"column:setting_market_id;primaryKey"`
	HandicapID      int             `gorm:"column:handicap_id;primaryKey"`
	WaterRate       decimal.Decimal `gorm:"column:water_rate"`
}

func (AccountWater) TableName() string { return "account_water" }

// AccountBetLimit 账户限额：账户 × 游戏 × 设置玩法组。
type AccountBetLimit struct {
	MemberID        int64           `gorm:"column:member_id;primaryKey"`
	GameID          int             `gorm:"column:game_id;primaryKey"`
	SettingMarketID int             `gorm:"column:setting_market_id;primaryKey"`
	OneBetMin       decimal.Decimal `gorm:"column:one_bet_min"`
	OneBetMax       decimal.Decimal `gorm:"column:one_bet_max"`
	OneItemMax      decimal.Decimal `gorm:"column:one_item_max"`
}

func (AccountBetLimit) TableName() string { return "account_bet_limit" }

// AccountHoldLine 线总占成（账户 × 彩种组）。
type AccountHoldLine struct {
	MemberID      int64           `gorm:"column:member_id;primaryKey"`
	BalanceGroup  int16           `gorm:"column:balance_group;primaryKey"`
	TotalHoldRate decimal.Decimal `gorm:"column:total_hold_rate"`
}

func (AccountHoldLine) TableName() string { return "account_hold_line" }

// AccountParentHold 上级占成（按子账户 × 游戏，生效时间制）。
type AccountParentHold struct {
	ID                uint64          `gorm:"column:id;primaryKey"`
	ChildMemberID     int64           `gorm:"column:child_member_id"`
	GameID            int             `gorm:"column:game_id"`
	ParentHoldRate    decimal.Decimal `gorm:"column:parent_hold_rate"`
	InterceptHoldRate decimal.Decimal `gorm:"column:intercept_hold_rate"`
	IsInterceptHold   bool            `gorm:"column:is_intercept_hold"`
	EffectiveFrom     time.Time       `gorm:"column:effective_from"`
}

func (AccountParentHold) TableName() string { return "account_parent_hold" }

// GameSettings 游戏期号参数。
type GameSettings struct {
	GameID          int    `gorm:"column:game_id;primaryKey"`
	Name            string `gorm:"column:name"`
	Family          string `gorm:"column:family"`
	PeriodSeconds   int    `gorm:"column:period_seconds"`
	OpenPhase       int    `gorm:"column:open_phase"`
	CloseSeconds    int    `gorm:"column:close_seconds"`
	CloseSecondsMin int    `gorm:"column:close_seconds_min"`
	CloseSecondsMax int    `gorm:"column:close_seconds_max"`
	PeriodDigits    int    `gorm:"column:period_digits"`
}

func (GameSettings) TableName() string { return "game_settings" }

// BetShare 下注时固化的分层快照（0 总控 / 1 公司 / 2-10 一级~九级代理）。
type BetShare struct {
	BetID        uint64          `gorm:"column:bet_id;primaryKey"`
	Level        int             `gorm:"column:level;primaryKey"`
	MemberID     int64           `gorm:"column:member_id"`
	HoldRate     decimal.Decimal `gorm:"column:hold_rate"`
	UpperHoldSum decimal.Decimal `gorm:"column:upper_hold_sum"`
	WaterRate    decimal.Decimal `gorm:"column:water_rate"`
	Odds         decimal.Decimal `gorm:"column:odds"`
}

func (BetShare) TableName() string { return "bet_shares" }

// BetShareResult 结算时写入的分层结果；报表全部由本表聚合。
type BetShareResult struct {
	BetID          uint64          `gorm:"column:bet_id;primaryKey"`
	Level          int             `gorm:"column:level;primaryKey"`
	ResultMoney    decimal.Decimal `gorm:"column:result_money"`
	WaterMoney     decimal.Decimal `gorm:"column:water_money"`
	CommissionDiff decimal.Decimal `gorm:"column:commission_diff"`
	OddsDiff       decimal.Decimal `gorm:"column:odds_diff"`
	Profit         decimal.Decimal `gorm:"column:profit"`
	TotalProfit    decimal.Decimal `gorm:"column:total_profit"`
	HoldTurnover   decimal.Decimal `gorm:"column:hold_turnover"`
	ProfitTurnover decimal.Decimal `gorm:"column:profit_turnover"`
}

func (BetShareResult) TableName() string { return "bet_share_results" }

// ItemExposure 同期同项累计（单项最高校验 + 即时注单视图）。
type ItemExposure struct {
	GameID   int             `gorm:"column:game_id;primaryKey"`
	PeriodNo string          `gorm:"column:period_no;primaryKey"`
	BetNo    int             `gorm:"column:bet_no;primaryKey"`
	MemberID int64           `gorm:"column:member_id;primaryKey"`
	Amount   decimal.Decimal `gorm:"column:amount"`
}

func (ItemExposure) TableName() string { return "item_exposure" }
