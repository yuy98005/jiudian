package bet

import (
	"encoding/json"
	"time"

	"github.com/shopspring/decimal"
)

func init() {
	// 原站资金/赔率字段是 JSON number，不是字符串；shopspring 默认加引号，必须全局对齐契约。
	decimal.MarshalJSONWithoutQuotes = true
}

// Bet 注单主表。金额字段全部使用 decimal，禁止 float 直接参与资金计算。
type Bet struct {
	ID                uint64          `gorm:"column:id;primaryKey" json:"BetId"`
	MemberID          int64           `gorm:"column:member_id" json:"MemberId"`
	SerialNo          int64           `gorm:"column:serial_no" json:"SerialNo"`
	GameID            int             `gorm:"column:game_id" json:"GameId"`
	PeriodNo          string          `gorm:"column:period_no" json:"PeriodNo"`
	BetNo             int             `gorm:"column:bet_no" json:"BetNo"`
	MarketTypeID      int             `gorm:"column:market_type_id" json:"MarketTypeId"`
	BetNoName         string          `gorm:"column:bet_no_name" json:"BetNoName"`
	Odds              decimal.Decimal `gorm:"column:odds" json:"Odds"`
	BetMoney          decimal.Decimal `gorm:"column:bet_money" json:"BetMoney"`
	UnitCount         int             `gorm:"column:unit_count" json:"UnitCount"`
	TotalMoney        decimal.Decimal `gorm:"column:total_money" json:"TotalMoney"`
	WaterRate         decimal.Decimal `gorm:"column:water_rate" json:"WaterRate"`
	HandicapID        int             `gorm:"column:handicap_id" json:"HandicapId"`
	FinanceSnapshot   json.RawMessage `gorm:"column:finance_snapshot;type:jsonb" json:"FinanceSnapshot"`
	CombinationItems  json.RawMessage `gorm:"column:combination_items;type:jsonb" json:"CombinationItems"`
	SettingMarketID   int             `gorm:"column:setting_market_id" json:"SettingMarketId"`
	ItemKey           string          `gorm:"column:item_key" json:"ItemKey"`
	BetStatus         int16           `gorm:"column:bet_status" json:"BetStatus"`
	SettleStatus      int16           `gorm:"column:settle_status" json:"SettleStatus"`
	ResultStatus      string          `gorm:"column:result_status" json:"ResultStatus"`
	ResultMoney       decimal.Decimal `gorm:"column:result_money" json:"ResultMoney"`
	ProfitMoney       decimal.Decimal `gorm:"column:profit_money" json:"ProfitMoney"`
	WaterMoney        decimal.Decimal `gorm:"column:water_money" json:"WaterMoney"`
	NetProfitMoney    decimal.Decimal `gorm:"column:net_profit_money" json:"NetProfitMoney"`
	SettleTime        *time.Time      `gorm:"column:settle_time" json:"SettleTime"`
	FollowBetSourceID *uint64         `gorm:"column:follow_bet_source_id" json:"SourceBetId,omitempty"`
	CreatedAt         time.Time       `gorm:"column:created_at" json:"CreatedAt"`
	UpdatedAt         time.Time       `gorm:"column:updated_at" json:"UpdatedAt"`
}

func (Bet) TableName() string { return "bets" }

type accountMoneyRow struct {
	PlatePending  bool            `gorm:"column:plate_pending"`
	MemberID      int64           `gorm:"column:member_id;primaryKey"`
	Account       string          `gorm:"column:account"`
	Balance       decimal.Decimal `gorm:"column:balance"`
	Credit        decimal.Decimal `gorm:"column:credit"`
	MoneyType     int16           `gorm:"column:money_type"`
	MemberLevel   int             `gorm:"column:member_level"`
	ParentID      int64           `gorm:"column:parent_id"`
	HandicapID    int             `gorm:"column:handicap_id"`
	TotalHoldRate decimal.Decimal `gorm:"column:total_hold_rate"`
	IsDisabled    bool            `gorm:"column:is_disabled"`
	IsLocked      bool            `gorm:"column:is_locked"`
	IsPaused      bool            `gorm:"column:is_paused"`
	IsLossLimited bool            `gorm:"column:is_loss_limited"`
	MaxLostMoney  decimal.Decimal `gorm:"column:max_lost_money"`
	CustomAccount string          `gorm:"column:custom_account"`
}

func (accountMoneyRow) TableName() string { return "accounts" }

type balanceLog struct {
	ID           uint64          `gorm:"column:id;primaryKey"`
	MemberID     int64           `gorm:"column:member_id"`
	ChangeType   string          `gorm:"column:change_type"`
	Amount       decimal.Decimal `gorm:"column:amount"`
	BalanceAfter decimal.Decimal `gorm:"column:balance_after"`
	RefID        string          `gorm:"column:ref_id"`
	Remark       string          `gorm:"column:remark"`
	CreatedAt    time.Time       `gorm:"column:created_at"`
}

func (balanceLog) TableName() string { return "balance_logs" }
