package bet

import (
	"context"
	"encoding/json"
	"errors"
	"log"
	"sort"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type followSetting struct {
	ID          int64
	OwnerID     int64
	Name        string
	Rate        int
	Orientation int
	Targets     []int64 `gorm:"serializer:json"`
	Games       []int   `gorm:"serializer:json"`
	Enabled     bool
	Revision    int64
	DeletedAt   *time.Time
}

func (followSetting) TableName() string { return "follow_bet_settings" }

type followMember struct {
	SettingID    int64 `gorm:"primaryKey"`
	MemberID     int64 `gorm:"primaryKey"`
	DispatchRate decimal.Decimal
	Disabled     bool
	Position     int
}

func (followMember) TableName() string { return "follow_bet_members" }

type followLog struct {
	ID           int64
	SettingID    int64
	SettingName  string
	Revision     int64
	GameID       int
	SourceBetID  *uint64
	MemberID     *int64
	Kind         string
	BeforeStatus string
	AfterStatus  string
	Description  string
	BetIDs       []uint64 `gorm:"serializer:json"`
	Attempts     int      `gorm:"default:0"`
	CreatedAt    time.Time
}

func (followLog) TableName() string { return "follow_bet_logs" }

const followAncestorsSQL = `
	WITH RECURSIVE lineage AS (
		SELECT member_id, parent_id FROM accounts WHERE member_id = ?
		UNION
		SELECT a.member_id, a.parent_id FROM accounts a JOIN lineage l ON a.member_id = l.parent_id
	)`

func followLineage(tx *gorm.DB, id int64) (map[int64]bool, error) {
	var ids []int64
	if err := tx.Raw(followAncestorsSQL+" SELECT member_id FROM lineage", id).Scan(&ids).Error; err != nil {
		return nil, err
	}
	out := make(map[int64]bool, len(ids))
	for _, id := range ids {
		out[id] = true
	}
	return out, nil
}

// Store copy intents with the winning DoBet transaction and its receipt. No
// follower account is locked by the source transaction.
func enqueueFollowBets(tx *gorm.DB, rows []*Bet) error {
	if len(rows) == 0 {
		return nil
	}
	source := rows[0]
	var intents []followLog
	err := tx.Raw(followAncestorsSQL+`
		SELECT s.id AS setting_id, s.name AS setting_name, s.revision, m.member_id
		FROM follow_bet_settings s JOIN follow_bet_members m ON m.setting_id = s.id
		WHERE s.enabled AND s.deleted_at IS NULL AND s.games @> jsonb_build_array(?::int)
		  AND m.dispatch_rate > 0 AND NOT m.disabled
		  AND EXISTS (SELECT 1 FROM lineage l WHERE l.member_id = s.owner_id)
		  AND EXISTS (SELECT 1 FROM lineage l WHERE s.targets @> jsonb_build_array(l.member_id))
		ORDER BY s.id, m.position`, source.MemberID, source.GameID).Scan(&intents).Error
	if err != nil || len(intents) == 0 {
		return err
	}
	for _, row := range rows {
		for i := range intents {
			intent := &intents[i]
			intent.ID, intent.CreatedAt = 0, time.Time{}
			intent.SourceBetID, intent.GameID = &row.ID, row.GameID
			intent.Kind, intent.BeforeStatus, intent.AfterStatus = "pending", "跟投中", "待处理"
			intent.Description = "源注单已成交"
		}
		if err := tx.CreateInBatches(intents, 100).Error; err != nil {
			return err
		}
	}
	return nil
}

// Reverse only catalogued pairs in the same game and market. The ranges are
// positions, not heuristics over arbitrary market suffixes (S6/H mapping).
func reverseFollowBet(catalog *OddsCatalog, gameID, betNo int) (int, string, bool) {
	family, _ := draw.GameType(gameID)
	market, tail := betNo/100, betNo%100
	if tail != 1 && tail != 2 {
		return 0, "", false
	}
	k := market % 10
	bigSmall, oddEven, dragonTiger := false, false, false
	switch family {
	case 1:
		p := (market - 2000) / 10
		bigSmall, oddEven, dragonTiger = p >= 0 && p <= 10 && k == 2, p >= 0 && p <= 10 && k == 3, p >= 1 && p <= 5 && k == 4
	case 2:
		p := (market - 1000) / 10
		bigSmall, oddEven, dragonTiger = p >= 0 && p <= 5 && k == 2, p >= 0 && p <= 5 && k == 3, market == 1014
	case 3:
		p := (market - 4000) / 10
		bigSmall = p >= 0 && p <= 8 && (k == 2 || k == 6)
		oddEven = p >= 0 && p <= 8 && (k == 3 || (p >= 1 && k == 7))
		dragonTiger = p >= 1 && p <= 4 && k == 4
	case 4:
		bigSmall, oddEven = market == 13002, market == 13003
	}
	if !bigSmall && !oddEven && !dragonTiger {
		return 0, "", false
	}
	other := market*100 + 3 - tail
	a, okA := catalog.Lookup(gameID, betNo)
	b, okB := catalog.Lookup(gameID, other)
	if !okA || !okB || a.MarketTypeID != market || b.MarketTypeID != market || !IsSupportedBet(gameID, other) {
		return 0, "", false
	}
	names := [2]string{"大", "小"}
	if oddEven {
		names = [2]string{"单", "双"}
	} else if dragonTiger {
		names = [2]string{"龙", "虎"}
	}
	return other, names[2-tail], true
}

func followAmount(money decimal.Decimal, rate int, dispatch decimal.Decimal) decimal.Decimal {
	// Sim inference, not a real-site result: apply both percentages before
	// rounding the positive per-unit amount half-up to cents.
	return money.Mul(decimal.NewFromInt(int64(rate))).Mul(dispatch).Shift(-4).Round(2)
}

// Split into cents without dropping the remainder. For combinations, each
// copy keeps the entire selection; one-bet caps apply to its total stake.
func followSplit(money, cap decimal.Decimal, units int) ([]decimal.Decimal, bool) {
	perCopy, _ := cap.QuoRem(decimal.NewFromInt(int64(units)), 2)
	if !cap.IsPositive() || money.LessThanOrEqual(perCopy) {
		return []decimal.Decimal{money}, false
	}
	if perCopy.IsZero() || money.GreaterThan(perCopy.Mul(decimal.NewFromInt(100))) {
		return nil, true
	}
	quotient, remainder := money.QuoRem(perCopy, 0)
	count := int(quotient.IntPart())
	if remainder.IsPositive() {
		count++
	}
	return splitFollowCents(money, count), false
}

func splitFollowCents(money decimal.Decimal, count int) []decimal.Decimal {
	cents := money.Shift(2).IntPart()
	rows := make([]decimal.Decimal, count)
	for i := range rows {
		n := cents / int64(count)
		if int64(i) < cents%int64(count) {
			n++
		}
		rows[i] = decimal.New(n, -2)
	}
	return rows
}

func followCombinationItem(source Bet, item *PlaceItem) error {
	if !isCombinationMarket(source.MarketTypeID) {
		return nil
	}
	var children []string
	if err := json.Unmarshal(source.CombinationItems, &children); err != nil {
		return err
	}
	var pool []int
	seen := map[int]bool{}
	for _, child := range children {
		ns, err := parseNumberList(json.RawMessage(child))
		if err != nil {
			return err
		}
		for _, n := range ns {
			if !seen[n] {
				pool = append(pool, n)
				seen[n] = true
			}
		}
	}
	sort.Ints(pool)
	item.ChildItem, _ = json.Marshal(pool)
	item.ChildItems = source.CombinationItems
	return nil
}

var errFollowRejected = errors.New("follow application rejected")

func (s *Service) processFollowIntent(ctx context.Context) (bool, error) {
	var processed bool
	err := s.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		var intent followLog
		err := tx.Clauses(clause.Locking{Strength: "UPDATE", Options: "SKIP LOCKED"}).
			Where("kind = 'pending' AND available_at <= now()").Order("available_at, id").First(&intent).Error
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil
		}
		if err != nil {
			return err
		}
		processed = true
		err = tx.Transaction(func(attempt *gorm.DB) error {
			return s.applyFollowIntent(ctx, attempt, intent)
		})
		if err == nil {
			return nil
		}
		// Keep one bad job from starving later events. The savepoint rolls
		// back every effect of the failed attempt before it is rescheduled.
		log.Printf("follow bet intent %d attempt failed: %T", intent.ID, err)
		update := map[string]any{"attempts": intent.Attempts + 1, "available_at": gorm.Expr("now() + interval '1 second'")}
		if intent.Attempts >= 4 {
			update["kind"], update["after_status"], update["description"] = "rejected", "未下注", "跟投处理失败"
		}
		return tx.Model(&intent).Updates(update).Error
	})
	return processed, err
}

func (s *Service) applyFollowIntent(ctx context.Context, tx *gorm.DB, intent followLog) error {
	reject := func(reason string) error {
		return tx.Model(&intent).Updates(map[string]any{
			"kind": "rejected", "after_status": "未下注", "description": reason, "created_at": s.now(),
		}).Error
	}
	var setting followSetting
	if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).First(&setting, intent.SettingID).Error; err != nil {
		return err
	}
	if !setting.Enabled || setting.DeletedAt != nil || setting.Revision != intent.Revision {
		return reject("跟投设置已停止、删除或修改")
	}
	var allocation followMember
	if err := tx.Where("setting_id = ? AND member_id = ?", setting.ID, *intent.MemberID).Take(&allocation).Error; err != nil {
		return err
	}
	if allocation.Disabled {
		return reject("投注会员的跟投功能已停止")
	}
	var source Bet
	if err := tx.First(&source, *intent.SourceBetID).Error; err != nil {
		return err
	}
	period, err := s.draw.CurrentPeriod(ctx, source.GameID)
	if err != nil {
		return err
	}
	if period.PeriodNo != source.PeriodNo || period.IsClosed || !businessOpen(s.now()) {
		return reject("源注单期数已封盘或切换")
	}
	sourceTree, err := followLineage(tx, source.MemberID)
	if err != nil {
		return err
	}
	matches := false
	for _, target := range setting.Targets {
		matches = matches || sourceTree[target]
	}
	memberTree, err := followLineage(tx, allocation.MemberID)
	if err != nil {
		return err
	}
	if !matches || !sourceTree[setting.OwnerID] || !memberTree[setting.OwnerID] {
		return reject("跟投对象或投注会员已不在所属代理范围")
	}
	var owner accountMoneyRow
	if err := tx.First(&owner, setting.OwnerID).Error; err != nil {
		return err
	}
	if reason, err := accountChainBetBlock(tx, owner, s.now()); err != nil {
		return err
	} else if reason != "" {
		return reject(reason)
	}
	item := PlaceItem{BetNo: source.BetNo, BetNoFullName: source.BetNoName}
	if setting.Orientation == 2 {
		var ok bool
		item.BetNo, item.BetNoFullName, ok = reverseFollowBet(s.odds, source.GameID, source.BetNo)
		if !ok {
			return reject("该投注项无两面反向")
		}
	} else if item.BetNoFullName == "" && source.GameID == 2103 {
		// Both type-2 browser templates map these two BetNos to these labels.
		switch item.BetNo {
		case 100201:
			item.BetNoFullName = "总和 总大"
		case 100202:
			item.BetNoFullName = "总和 总小"
		}
	}
	if err := followCombinationItem(source, &item); err != nil {
		return reject("源注单连码选号异常")
	}
	var account accountMoneyRow
	if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).First(&account, allocation.MemberID).Error; err != nil {
		return err
	}
	reason, err := accountChainBetBlock(tx, account, s.now())
	if err != nil {
		return err
	}
	if reason != "" {
		return reject(reason)
	}
	deal, exists, err := resolveDealOdds(tx, s.odds, source.GameID, item.BetNo, account.HandicapID)
	if err != nil {
		return err
	}
	// Do not stop a member for a hypothetical split on a currently
	// unavailable market. The shared placement still revalidates these gates.
	if !exists || !deal.Odds.IsPositive() {
		return reject("投注项不存在或赔率无效")
	}
	var paused int64
	if err := tx.Table("game_market_controls").
		Where("game_id = ? AND market_type_id = ? AND is_paused", source.GameID, deal.MarketTypeID).Count(&paused).Error; err != nil {
		return err
	}
	if deal.IsPaused != 0 || paused > 0 {
		return reject("该投注项已停押")
	}
	var closed int64
	if err := tx.Model(&draw.GameControl{}).Where("game_id = ? AND NOT is_open", source.GameID).Count(&closed).Error; err != nil {
		return err
	}
	if closed > 0 {
		return reject("该游戏已人工收盘，停止投注")
	}
	var cap decimal.Decimal
	if deal.Group != nil {
		_, cap, _, err = resolveBetLimit(tx, account.MemberID, source.GameID, deal.Group.SettingMarketID, deal.Matrix)
		if err != nil {
			return err
		}
	}
	amount := followAmount(source.BetMoney, setting.Rate, allocation.DispatchRate)
	amounts, stop := followSplit(amount, cap, max(1, source.UnitCount))
	if stop {
		if err := tx.Model(&allocation).Update("disabled", true).Error; err != nil {
			return err
		}
		if err := recordFollowStatus(tx, setting, "跟投中", "投注会员停跟", "拆单超过100笔", &allocation.MemberID); err != nil {
			return err
		}
		return reject("拆单超过100笔，系统已停止此投注会员跟投")
	}
	req := PlaceRequest{GameID: source.GameID, PeriodNo: source.PeriodNo, followBetSourceID: &source.ID}
	for _, amount := range amounts {
		item.BetMoney = amount
		req.BetItems = append(req.BetItems, item)
	}
	var ids []uint64
	// A split allocation is all-or-nothing. Preserve the source and rejection
	// audit, but undo any accepted pieces if another piece fails normal DoBet.
	err = tx.Transaction(func(copyTx *gorm.DB) error {
		out, err := s.placeInTx(ctx, copyTx, allocation.MemberID, req, true)
		if err != nil {
			return err
		}
		if out.Data == nil || out.Status != 1 {
			reason = out.Message
			return errFollowRejected
		}
		for _, result := range out.Data.BetItems {
			if result.BetID == 0 {
				reason = result.FailReason
				return errFollowRejected
			}
			ids = append(ids, result.BetID)
		}
		return nil
	})
	if errors.Is(err, errFollowRejected) {
		return reject(reason)
	}
	if err != nil {
		return err
	}
	betIDs, err := json.Marshal(ids)
	if err != nil {
		return err
	}
	return tx.Model(&intent).Updates(map[string]any{
		"kind": "generated", "after_status": "已下注", "description": "跟投注单已生成",
		"bet_ids": string(betIDs), "created_at": s.now(),
	}).Error
}

func recordFollowStatus(tx *gorm.DB, setting followSetting, before, after, description string, memberID *int64) error {
	return tx.Create(&followLog{
		SettingID: setting.ID, SettingName: setting.Name, Kind: "status", MemberID: memberID,
		BeforeStatus: before, AfterStatus: after, Description: description,
	}).Error
}

func (s *Service) RunFollowBets(ctx context.Context) {
	ticker := time.NewTicker(250 * time.Millisecond)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
		for i := 0; i < 64 && ctx.Err() == nil; i++ {
			processed, err := s.processFollowIntent(ctx)
			if err != nil {
				log.Printf("follow bet intent transaction failed: %T", err)
				break
			}
			if !processed {
				break
			}
		}
	}
}
