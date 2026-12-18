package bet

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strconv"
	"strings"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

const (
	defaultWaterRate = "0.865" // 首个纵切快照；完整盘口×玩法退水矩阵在 P0-4 接管。
	minBetMoney      = "2"
	oddsTolerance    = "0.000051"
)

type drawProvider interface {
	CurrentPeriod(ctx context.Context, gameID int) (*draw.Period, error)
	Result(ctx context.Context, gameID int, periodNo string) (*draw.Result, error)
}

type Service struct {
	db   *gorm.DB
	odds *OddsCatalog
	draw drawProvider
	now  func() time.Time
}

func NewService(db *gorm.DB, odds *OddsCatalog, drawService drawProvider) *Service {
	return &Service{db: db, odds: odds, draw: drawService, now: time.Now}
}

func (s *Service) SetClock(now func() time.Time) {
	if now != nil {
		s.now = now
	}
}

type PlaceRequest struct {
	GameID            int         `json:"gameId"`
	PeriodNo          string      `json:"periodNo"`
	BetItems          []PlaceItem `json:"betItems"`
	followBetSourceID *uint64
}

// UnmarshalJSON 兼容原站前端契约：H5 会把 PeriodNo 作为 JSON number 提交，
// 而后端/部分脚本会作为 string 提交。资金金额仍由 shopspring decimal 自己严格解析。
func (r *PlaceRequest) UnmarshalJSON(data []byte) error {
	var wire struct {
		GameID   int             `json:"gameId"`
		PeriodNo json.RawMessage `json:"periodNo"`
		BetItems []PlaceItem     `json:"betItems"`
	}
	if err := json.Unmarshal(data, &wire); err != nil {
		return err
	}
	periodRaw := strings.TrimSpace(string(wire.PeriodNo))
	switch periodRaw {
	case "", "null":
		r.PeriodNo = ""
	default:
		var periodText string
		if err := json.Unmarshal(wire.PeriodNo, &periodText); err == nil {
			r.PeriodNo = periodText
		} else {
			var periodNumber json.Number
			if err := json.Unmarshal(wire.PeriodNo, &periodNumber); err != nil {
				return fmt.Errorf("periodNo 必须是字符串或数字")
			}
			r.PeriodNo = periodNumber.String()
		}
	}
	r.GameID = wire.GameID
	r.BetItems = wire.BetItems
	return nil
}

type PlaceItem struct {
	BetNo         int             `json:"betNo"`
	BetNoFullName string          `json:"betNoFullName"`
	Odds          decimal.Decimal `json:"odds"`
	BetMoney      decimal.Decimal `json:"betMoney"`
	ChildItem     json.RawMessage `json:"childItem,omitempty"`
	ChildItems    json.RawMessage `json:"childItems,omitempty"`
	SubBetItem    json.RawMessage `json:"subBetItem,omitempty"`
	HandicapID    int             `json:"handicapId,omitempty"`
}

// UnmarshalJSON 兼容 PC 原生前端：DOM id 会以字符串形式提交 BetNo。
// 只接受整数值或整数字符串；小数、空串和非数字仍拒绝，避免把畸形资金请求放宽。
func (item *PlaceItem) UnmarshalJSON(data []byte) error {
	var wire struct {
		BetNo         json.RawMessage `json:"betNo"`
		BetNoFullName string          `json:"betNoFullName"`
		Odds          decimal.Decimal `json:"odds"`
		BetMoney      decimal.Decimal `json:"betMoney"`
		ChildItem     json.RawMessage `json:"childItem,omitempty"`
		ChildItems    json.RawMessage `json:"childItems,omitempty"`
		SubBetItem    json.RawMessage `json:"subBetItem,omitempty"`
	}
	if err := json.Unmarshal(data, &wire); err != nil {
		return err
	}
	betNo, err := jsonInteger(wire.BetNo, "betNo")
	if err != nil {
		return err
	}
	// 请求盘号不参与成交。非法类型、非法值都在这里丢掉，不能让解码失败变成「投注参数错误」。
	item.BetNo = betNo
	item.BetNoFullName = wire.BetNoFullName
	item.Odds = wire.Odds
	item.BetMoney = wire.BetMoney
	item.ChildItem = wire.ChildItem
	item.ChildItems = wire.ChildItems
	item.SubBetItem = wire.SubBetItem
	item.HandicapID = 0
	return nil
}

func jsonInteger(raw json.RawMessage, field string) (int, error) {
	text := strings.TrimSpace(string(raw))
	if text == "" || text == "null" {
		return 0, nil
	}
	var quoted string
	if err := json.Unmarshal(raw, &quoted); err == nil {
		value, convErr := strconv.Atoi(strings.TrimSpace(quoted))
		if convErr != nil {
			return 0, fmt.Errorf("%s 必须是整数", field)
		}
		return value, nil
	}
	var number json.Number
	if err := json.Unmarshal(raw, &number); err != nil {
		return 0, fmt.Errorf("%s 必须是整数", field)
	}
	value, err := strconv.ParseInt(number.String(), 10, 0)
	if err != nil {
		return 0, fmt.Errorf("%s 必须是整数", field)
	}
	return int(value), nil
}

type PlaceItemResult struct {
	BetID              uint64          `json:"BetId"`
	SerialNo           int64           `json:"SerialNo"`
	BetNo              int             `json:"BetNo"`
	Odds               decimal.Decimal `json:"Odds"`
	BetMoney           decimal.Decimal `json:"BetMoney"`
	TotalMoney         decimal.Decimal `json:"TotalBetMoney"`
	BetTime            string          `json:"BetTime"`
	Status             int             `json:"Status"`
	FailStatus         int             `json:"FailStatus"`
	FailReason         string          `json:"FailReason"`
	SupposeWinMoney    decimal.Decimal `json:"SupposeWinMoney"`
	CompareNumber      any             `json:"CompareNumber"`
	ChildItem          any             `json:"ChildItem"`
	ChildItems         any             `json:"ChildItems"`
	RefBetID           uint64          `json:"RefBetId"`
	TargetBetID        uint64          `json:"TargetBetId"`
	SplitSerialNo      int64           `json:"SplitSerialNo"`
	TargetBackendID    uint64          `json:"TargetBackendId"`
	TargetCompanyID    uint64          `json:"TargetCompanyId"`
	FollowBetSettingID uint64          `json:"FollowBetSettingId"`
	WayBetPkID         uint64          `json:"WayBetPkId"`
	WayBetMoney        decimal.Decimal `json:"WayBetMoney"`
}

type PlaceData struct {
	BetWay          int               `json:"BetWay"`
	PeriodNo        json.Number       `json:"PeriodNo"`
	BetItems        []PlaceItemResult `json:"BetItems"`
	UseLastOdds     int               `json:"UseLastOdds"`
	HandicapID      int               `json:"HandicapId"`
	ThewaySettingID int               `json:"ThewaySettingId"`
	ThewayTypeID    int               `json:"ThewayTypeId"`
	ThewayTypePkID  int               `json:"ThewayTypePkId"`
	ThewayTypePkIDs any               `json:"ThewayTypePkIds"`
	PostTicks       int64             `json:"PostTicks"`
}

type PlaceOutcome struct {
	Status  int
	Message string
	Data    *PlaceData
}

// accountHandicapID 是账户当前盘。缺省或越界按 1，请求盘号不能改它。
func accountHandicapID(id int) int {
	if id < 1 || id > 9 {
		return 1
	}
	return id
}

// CurrentHandicap 读取会员账户上的当前盘。没有会员或没有账户行时按缺省盘 1。
func (s *Service) CurrentHandicap(ctx context.Context, memberID int64) (int, error) {
	if memberID <= 0 || s == nil || s.db == nil {
		return 1, nil
	}
	var account accountMoneyRow
	err := s.db.WithContext(ctx).Select("member_id", "handicap_id").
		Where("member_id = ?", memberID).First(&account).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return 1, nil
	}
	if err != nil {
		return 0, err
	}
	return accountHandicapID(account.HandicapID), nil
}

func businessOpen(now time.Time) bool {
	hour := now.In(platformLocation).Hour()
	return hour >= 9 || hour < 4
}

func hasCombinationPayload(raw json.RawMessage) bool {
	text := strings.TrimSpace(string(raw))
	return text != "" && text != "null" && text != "[]" && text != "{}"
}

func rejectItem(item PlaceItem, reason string, nowText string) PlaceItemResult {
	return PlaceItemResult{
		BetNo:      item.BetNo,
		Odds:       item.Odds,
		BetMoney:   item.BetMoney,
		TotalMoney: item.BetMoney,
		BetTime:    nowText,
		Status:     3,
		FailStatus: 3,
		FailReason: reason,
	}
}

// Place 处理标准单注下注。事务边界：锁账户→复核期号→插注单→扣余额→写流水，任一系统错误整体回滚。
func (s *Service) Place(ctx context.Context, memberID int64, req PlaceRequest) (*PlaceOutcome, error) {
	var outcome *PlaceOutcome
	err := s.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		var err error
		outcome, err = s.placeInTx(ctx, tx, memberID, req, false)
		return err
	})
	if err != nil {
		return nil, err
	}
	return outcome, nil
}

// placeInTx is shared by DoBet, WayBet and FollowBet automatic orders.
// Only automatic placement may use the current execution odds without a client-supplied quote.
func (s *Service) placeInTx(ctx context.Context, tx *gorm.DB, memberID int64, req PlaceRequest, automatic bool) (*PlaceOutcome, error) {
	if len(req.BetItems) == 0 {
		return &PlaceOutcome{Status: 2, Message: "投注参数错误"}, nil
	}
	period, err := s.draw.CurrentPeriod(ctx, req.GameID)
	if err != nil {
		return &PlaceOutcome{Status: 2, Message: "游戏参数错误"}, nil
	}
	if req.PeriodNo != "" && req.PeriodNo != period.PeriodNo {
		return &PlaceOutcome{Status: 2, Message: "期数参数不正确"}, nil
	}
	if !businessOpen(s.now()) {
		return &PlaceOutcome{Status: 2, Message: "休市中，停止投注"}, nil
	}
	if period.IsClosed {
		return &PlaceOutcome{Status: 2, Message: "已封盘，停止投注"}, nil
	}

	nowText := s.now().Format("2006-01-02 15:04:05")
	itemResults := make([]PlaceItemResult, len(req.BetItems))
	outcome := &PlaceOutcome{Status: 1, Data: &PlaceData{
		BetWay: 1, PeriodNo: json.Number(period.PeriodNo), UseLastOdds: 0, HandicapID: 1,
	}}

	err = func() error {
		// 下注是钱：在账户行锁内复核期号/余额并顺序记账，避免并发透支。
		var account accountMoneyRow
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("member_id = ?", memberID).First(&account).Error; err != nil {
			return err
		}
		if account.PlatePending {
			outcome.Status, outcome.Message, outcome.Data = 2, "盘口同步中，请稍后再试", nil
			return nil
		}
		periodNow, err := s.draw.CurrentPeriod(ctx, req.GameID)
		if err != nil {
			return err
		}
		if period.PeriodNo != periodNow.PeriodNo {
			outcome.Status, outcome.Message, outcome.Data = 2, "期数参数不正确", nil
			return nil
		}
		now := s.now()
		if periodNow.IsClosed || !businessOpen(now) {
			outcome.Status, outcome.Message, outcome.Data = 2, "已封盘或休市，停止投注", nil
			return nil
		}
		var control draw.GameControl
		controlErr := tx.Where("game_id = ?", req.GameID).First(&control).Error
		if controlErr == nil && !control.IsOpen {
			outcome.Status, outcome.Message, outcome.Data = 2, "该游戏已人工收盘，停止投注", nil
			return nil
		}
		if controlErr != nil && !errors.Is(controlErr, gorm.ErrRecordNotFound) {
			return controlErr
		}

		blockReason, err := accountChainBetBlock(tx, account, now)
		if err != nil {
			return err
		}
		if blockReason != "" {
			outcome.Status, outcome.Message, outcome.Data = 2, blockReason, nil
			return nil
		}
		if account.MemberLevel != 11 {
			outcome.Status, outcome.Message, outcome.Data = 2, "代理账号不能下注", nil
			return nil
		}

		available := account.Balance
		minMoney := decimal.RequireFromString(minBetMoney)
		tolerance := decimal.RequireFromString(oddsTolerance)
		validRows := make([]*Bet, 0, len(req.BetItems))
		validShares := make([][]BetShare, 0, len(req.BetItems))
		validIndexes := make([]int, 0, len(req.BetItems))
		pendingExposure := make(map[int]decimal.Decimal, len(req.BetItems))

		var pausedMarkets []int
		if err := tx.Table("game_market_controls").Where("game_id = ? AND is_paused", req.GameID).
			Pluck("market_type_id", &pausedMarkets).Error; err != nil {
			return err
		}
		marketPaused := make(map[int]bool, len(pausedMarkets))
		for _, market := range pausedMarkets {
			marketPaused[market] = true
		}
		// 请求项里的 HandicapID 不能覆盖账户当前盘。不一致时仍按当前盘计价。
		handicapID := accountHandicapID(account.HandicapID)
		outcome.Data.HandicapID = handicapID
		for index, item := range req.BetItems {
			deal, exists, oddsErr := resolveDealOdds(tx, s.odds, req.GameID, item.BetNo, handicapID)
			if oddsErr != nil {
				return oddsErr
			}
			supported := exists && IsSupportedBet(req.GameID, item.BetNo)
			if supported {
				// Fallback quotes are for reads, not for accepting funds. Fail the
				// transaction before validating money against an unconfigured quote.
				if deal.Group == nil {
					return fmt.Errorf("bet_item_setting_map 缺投注项 game=%d bet=%d", req.GameID, item.BetNo)
				}
				if deal.Matrix == nil {
					return fmt.Errorf("odds_matrix 缺格 game=%d group=%d handicap=%d", req.GameID, deal.Group.SettingMarketID, handicapID)
				}
			}
			marketTypeID := 0
			isPaused := 0
			if deal != nil {
				marketTypeID = deal.MarketTypeID
				isPaused = deal.IsPaused
			}
			reason := ""
			isCombo := isCombinationMarket(marketTypeID)
			var comboRows []string
			var comboRaw json.RawMessage
			var comboErr error
			if isCombo {
				comboRows, comboRaw, comboErr = parseCombinationSpec(item)
			}
			money := item.BetMoney.Round(2)
			unitCount := max(1, len(comboRows))
			totalMoney := money.Mul(decimal.NewFromInt(int64(unitCount))).Round(2)
			switch {
			case !exists:
				reason = "投注项不存在"
			case !supported:
				reason = "该玩法暂未接入后端结算"
			case !isCombo && (hasCombinationPayload(item.ChildItem) || hasCombinationPayload(item.ChildItems) || hasCombinationPayload(item.SubBetItem)):
				reason = "组合投注暂未接入后端结算"
			case isCombo && comboErr != nil:
				reason = comboErr.Error()
			case !item.BetMoney.IsPositive():
				reason = "请输入正确的下注金额"
			case !item.BetMoney.Equal(item.BetMoney.Round(2)):
				reason = "下注金额最多两位小数"
			case item.BetMoney.LessThan(minMoney):
				reason = "低于单注最低金额"
			case !deal.Odds.IsPositive() || (!automatic && !item.Odds.IsPositive()):
				reason = "赔率参数错误"
			case isPaused != 0 || marketPaused[marketTypeID]:
				reason = "该投注项已停押"
			case !automatic && deal.Odds.Sub(item.Odds).Abs().GreaterThan(tolerance):
				reason = "赔率已变动，请确认后重新投注"
			case totalMoney.GreaterThan(available):
				reason = "余额不足"
			}
			// 单注最高/单项最高限额（账户配置优先，缺省矩阵组默认；文案待 Q5 取证核对）
			if reason == "" {
				minBet, maxBet, itemMax, limitErr := resolveBetLimit(tx, memberID, req.GameID, deal.Group.SettingMarketID, deal.Matrix)
				if limitErr != nil {
					return limitErr
				}
				switch {
				case minBet.IsPositive() && money.LessThan(minBet):
					reason = "低于单注最低金额"
				case maxBet.IsPositive() && totalMoney.GreaterThan(maxBet):
					reason = "超过单注最高限额"
				case itemMax.IsPositive():
					exposure, expErr := currentExposure(tx, req.GameID, periodNow.PeriodNo, item.BetNo, memberID)
					if expErr != nil {
						return expErr
					}
					pending := pendingExposure[item.BetNo]
					if exposure.Add(pending).Add(totalMoney).GreaterThan(itemMax) {
						reason = "超过单项最高限额"
						if pending.IsPositive() {
							// Earlier items are only staged. Reject the entire batch
							// before inserting orders, exposure or ledger entries.
							outcome.Status, outcome.Message, outcome.Data = 2, reason, nil
							return nil
						}
					}
				}
			}
			if reason != "" {
				itemResults[index] = rejectItem(item, reason, nowText)
				continue
			}
			pendingExposure[item.BetNo] = pendingExposure[item.BetNo].Add(totalMoney)

			// 分层快照：加载账户链，计算各级实际占成（settlement-spec 1.4-1.5）
			settingMarketID := deal.Group.SettingMarketID
			chain, companyLeft, chainErr := loadShareChain(tx, account, req.GameID, settingMarketID, handicapID, deal.Odds, s.now())
			if chainErr != nil {
				return chainErr
			}
			waterRate := chain[0].WaterRate
			shareRows, chainErr := ComputeShares(chain, companyLeft, companyTotalHoldDefault)
			if chainErr != nil {
				return chainErr
			}
			betNoName := item.BetNoFullName
			if name := serialName(req.GameID, item.BetNo); name != "" {
				betNoName = name
			}
			if !automatic && !isCombo && strings.TrimSpace(betNoName) == "" {
				family, _ := draw.GameType(req.GameID)
				// Reuse the order labels used by WayBet for known racing and K3 selections.
				if family == 1 || family == 4 {
					if _, known := s.odds.Lookup(req.GameID, item.BetNo); known {
						betNoName = wayBetOrderName(family, item.BetNo)
					}
				}
			}
			row := &Bet{
				MemberID:          memberID,
				GameID:            req.GameID,
				PeriodNo:          periodNow.PeriodNo,
				BetNo:             item.BetNo,
				MarketTypeID:      marketTypeID,
				BetNoName:         betNoName,
				Odds:              deal.Odds,
				BetMoney:          money,
				UnitCount:         unitCount,
				TotalMoney:        totalMoney,
				WaterRate:         waterRate,
				HandicapID:        handicapID,
				FinanceSnapshot:   json.RawMessage(`{}`),
				CombinationItems:  comboRaw,
				BetStatus:         1,
				SettleStatus:      0,
				SettingMarketID:   settingMarketID,
				ItemKey:           strconv.Itoa(item.BetNo),
				CreatedAt:         s.now(),
				UpdatedAt:         s.now(),
				FollowBetSourceID: req.followBetSourceID,
			}
			validRows = append(validRows, row)
			validShares = append(validShares, shareRows)
			validIndexes = append(validIndexes, index)
			available = available.Sub(totalMoney)
			itemResults[index] = PlaceItemResult{
				BetNo:           item.BetNo,
				Odds:            deal.Odds,
				BetMoney:        money,
				TotalMoney:      totalMoney,
				BetTime:         nowText,
				Status:          1,
				FailStatus:      0,
				FailReason:      "已确定",
				SupposeWinMoney: totalMoney.Mul(deal.Odds.Sub(decimal.NewFromInt(1))).Round(4),
			}
			if isCombo {
				itemResults[index].ChildItem = string(item.ChildItem)
				itemResults[index].ChildItems = comboRows
			}
		}

		if len(validRows) > 0 {
			for i, row := range validRows {
				if err := tx.Create(row).Error; err != nil {
					return err
				}
				for j := range validShares[i] {
					validShares[i][j].BetID = row.ID
					if err := tx.Create(&validShares[i][j]).Error; err != nil {
						return err
					}
				}
				if err := bumpExposure(tx, row, validShares[i]); err != nil {
					return err
				}
			}

			runningBalance := account.Balance
			logs := make([]balanceLog, 0, len(validRows))
			for i, row := range validRows {
				runningBalance = runningBalance.Sub(row.TotalMoney)
				row.SerialNo = time.Now().UnixMilli()*10000 + int64(row.ID%10000)
				if err := tx.Model(&Bet{}).Where("id = ?", row.ID).Update("serial_no", row.SerialNo).Error; err != nil {
					return err
				}
				itemResults[validIndexes[i]].BetID = row.ID
				itemResults[validIndexes[i]].SerialNo = row.SerialNo
				logs = append(logs, balanceLog{
					MemberID:     memberID,
					ChangeType:   "bet",
					Amount:       row.TotalMoney.Neg(),
					BalanceAfter: runningBalance,
					RefID:        strconv.FormatUint(row.ID, 10),
					Remark:       fmt.Sprintf("下注 %s 期 %d", row.PeriodNo, row.BetNo),
				})
			}
			if err := tx.Model(&accountMoneyRow{}).
				Where("member_id = ?", memberID).
				Updates(map[string]any{"balance": runningBalance, "updated_at": time.Now()}).Error; err != nil {
				return err
			}
			for i := range logs {
				if err := tx.Create(&logs[i]).Error; err != nil {
					return err
				}
			}
			if req.followBetSourceID == nil {
				if err := enqueueFollowBets(tx, validRows); err != nil {
					return err
				}
			}
		}
		outcome.Data.BetItems = itemResults
		return nil
	}()
	if err != nil {
		return nil, err
	}
	return outcome, nil
}

// History 返回会员最近注单（M3 对账/联调薄片；完整历史契约后续按原站字段补）。
func (s *Service) History(ctx context.Context, memberID int64, limit int) ([]Bet, error) {
	if limit <= 0 || limit > 200 {
		limit = 50
	}
	rows := make([]Bet, 0, limit)
	err := s.db.WithContext(ctx).
		Where("member_id = ?", memberID).
		Order("id DESC").Limit(limit).Find(&rows).Error
	return rows, err
}
