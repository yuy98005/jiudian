package report

import (
	"context"
	"fmt"
	"strconv"
	"time"

	"github.com/shopspring/decimal"
)

// 分类账按玩法汇总，不复用总账的下级账号行。
// 范围与总账相同：查看者在 bet_shares 上的占成，外加无快照时的下级树。
// marketcategoryid=0 时一行一个玩法（BetNo=0，点击后仍走本接口）；
// 大于 0 时只展开该玩法的投注项（BetNo>0，页面再进入注单明细）。

const (
	ledgerCategoryNameSQL = `COALESCE(NULLIF(MAX(m.bet_market_name), ''), NULLIF(MAX(split_part(COALESCE(b.bet_no_name, ''), ' ', 1)), ''), '其它')`
	ledgerItemNameSQL     = `COALESCE(NULLIF(MAX(m.item_name), ''), NULLIF(MAX(b.bet_no_name), ''), NULLIF(MAX(m.bet_market_name), ''), '其它')`
)

// LedgerRow 分类账一行。金额列与总账同源；分类身份用玩法字段，不用 ChildAccount。
type LedgerRow struct {
	SummaryRow
	CategoryName     string `json:"CategoryName"`
	MarketCategoryId int    `json:"MarketCategoryId"`
	BetNo            int    `json:"BetNo"`
	LedgerLargerId   int    `json:"LedgerLargerId"`
	GameId           int    `json:"GameId"`
}

// LedgerData GET /Report/GetLedgerSummary 响应。CurrentLevel 供分类账模板显示本级列。
type LedgerData struct {
	PathInfo     PathInfo    `json:"PathInfo"`
	DataList     []LedgerRow `json:"DataList"`
	CurrentLevel int         `json:"CurrentLevel"`
	ParentLevel  int         `json:"ParentLevel"`
	ChildLevel   int         `json:"ChildLevel"`
	PageIndex    int         `json:"PageIndex"`
	PageCount    int         `json:"PageCount"`
	PageSize     int         `json:"PageSize"`
	RecordCount  int         `json:"RecordCount"`
}

type ledgerScan struct {
	GameID           int
	MarketCategoryID int
	BetNo            int
	CategoryName     string
	raw              aggRow
}

// Ledger GET /Report/GetLedgerSummary。空日期返回 Status=1 且 DataList 为空，不把缺路由当成空表。
func (s *Service) Ledger(ctx context.Context, viewer Account, q Query) (*LedgerData, error) {
	target, err := s.resolveTarget(ctx, viewer, q)
	if err != nil {
		return nil, err
	}
	from, to, err := parseRange(q.StartDate, q.EndDate)
	if err != nil {
		return nil, err
	}
	if err := s.checkRange(ctx, target.Level, from, to); err != nil {
		return nil, err
	}
	scanned, err := s.aggLedger(ctx, viewer, target, q, from, to)
	if err != nil {
		return nil, err
	}
	childType := ChildTypeLedgerCategory
	if q.MarketCategoryID > 0 {
		childType = ChildTypeLedgerItem
	}
	rows := make([]LedgerRow, 0, len(scanned))
	for _, raw := range scanned {
		built := s.buildRow(target, Account{}, childType, LevelMember, raw.raw, "", "", target.Level)
		built.ChildAccount = nil
		built.ChildId = 0
		built.ChildNickname = ""
		rows = append(rows, LedgerRow{
			SummaryRow:       built,
			CategoryName:     raw.CategoryName,
			MarketCategoryId: raw.MarketCategoryID,
			BetNo:            raw.BetNo,
			GameId:           raw.GameID,
		})
	}
	if len(rows) > 0 {
		base := make([]SummaryRow, len(rows))
		for i := range rows {
			base[i] = rows[i].SummaryRow
		}
		fillTurnOverRates(base)
		for i := range rows {
			rows[i].ChildHoldMoneyTurnOverRate = base[i].ChildHoldMoneyTurnOverRate
		}
	}
	page, pageIndex, pageSize, pageCount := reportPage(rows, q)
	data := &LedgerData{
		PathInfo:     PathInfo{ReportName: "分类账"},
		DataList:     []LedgerRow{},
		CurrentLevel: target.Level,
		ParentLevel:  target.Level,
		ChildLevel:   LevelMember,
		PageIndex:    pageIndex,
		PageSize:     pageSize,
		PageCount:    pageCount,
		RecordCount:  len(rows),
	}
	if len(page) == 0 {
		return data, nil
	}
	start := (pageIndex - 1) * pageSize
	for i := range page {
		page[i].OrderNo = start + i + 1
	}
	data.DataList = appendLedgerFooter(page, rows)
	return data, nil
}

func appendLedgerFooter(page, all []LedgerRow) []LedgerRow {
	pageBase := make([]SummaryRow, len(page))
	allBase := make([]SummaryRow, len(all))
	for i := range page {
		pageBase[i] = page[i].SummaryRow
	}
	for i := range all {
		allBase[i] = all[i].SummaryRow
	}
	foot := appendFooter(pageBase, allBase)
	out := append([]LedgerRow{}, page...)
	for _, extra := range foot[len(page):] {
		extra.ChildAccount = nil
		out = append(out, LedgerRow{SummaryRow: extra})
	}
	return out
}

// ledgerSQL keeps summary and item detail on the same authorized bets.
// The projection is supplied only by the two report queries below.
func (s *Service) ledgerSQL(ctx context.Context, viewer, target Account, q Query, from, to time.Time, projection string) (string, []any, error) {
	legacyOK, err := s.canUseLegacyTree(ctx, viewer, target, q)
	if err != nil {
		return "", nil, err
	}
	// 占位符顺序必须与 SQL 文本一致：下级树三处、占成归属、本级层级、日期两端。
	args := []any{target.MemberID, legacyOK && (q.BranchID <= 0 || q.mixedBranch()), target.MemberID, target.MemberID, target.Level, from, to}
	marketFilter := ""
	if q.MarketCategoryID > 0 {
		marketFilter = " AND COALESCE(m.bet_market_id, b.market_type_id) = ?"
	}
	gameFilter := ""
	if len(q.GameIDs) > 0 {
		gameFilter = " AND b.game_id IN ?"
	}
	settleFilter, settleArg := settleStatusSQL(q.SettleStatus)
	periodFilter := ""
	if q.PeriodNo != 0 {
		periodFilter = " AND b.period_no = ?"
	}
	viewerFilter := ""
	if !q.Admin && viewer.MemberID != target.MemberID {
		viewerFilter = ` AND (legacy.acc_id IS NOT NULL OR EXISTS (
            SELECT 1 FROM bet_shares v WHERE v.bet_id = b.id AND v.member_id = ?
              AND v.level BETWEEN 1 AND sp.level - 1))`
	}
	sql := fmt.Sprintf(`
WITH RECURSIVE legacy AS (
    SELECT a.member_id AS acc_id
    FROM accounts a WHERE a.parent_id = ? AND a.member_id <> 0 AND a.member_id <> a.parent_id AND ?
    UNION
    SELECT a.member_id
    FROM accounts a JOIN legacy l ON a.parent_id = l.acc_id WHERE a.member_id <> 0 AND a.member_id <> ?
)
SELECT %s
FROM bets b `+joinReportOwner+`
LEFT JOIN legacy ON legacy.acc_id = b.member_id AND sp.level IS NULL AND `+missingSnapshot+`
CROSS JOIN LATERAL (SELECT COALESCE(sp.level, ?) AS parent_level) owner_level
LEFT JOIN bet_item_setting_map m ON m.game_id = b.game_id AND m.bet_no = b.bet_no
LEFT JOIN bet_share_results rp ON rp.bet_id = b.id AND rp.level = sp.level
WHERE b.created_at >= ? AND b.created_at < ? AND (sp.level IS NOT NULL OR legacy.acc_id IS NOT NULL)%s%s%s%s%s`, projection, gameFilter, settleFilter, periodFilter, marketFilter, viewerFilter)

	if len(q.GameIDs) > 0 {
		args = append(args, q.GameIDs)
	}
	args = append(args, settleArg)
	if q.PeriodNo != 0 {
		args = append(args, strconv.FormatInt(q.PeriodNo, 10))
	}
	if q.MarketCategoryID > 0 {
		args = append(args, q.MarketCategoryID)
	}
	if !q.Admin && viewer.MemberID != target.MemberID {
		args = append(args, viewer.MemberID)
	}
	branchScope, branchArgs := q.reportBranchScope()
	sql += branchScope
	args = append(args, branchArgs...)

	return sql, args, nil
}

func (s *Service) aggLedger(ctx context.Context, viewer, target Account, q Query, from, to time.Time) ([]ledgerScan, error) {
	betNoSQL := "0"
	groupBet := ""
	nameSQL := ledgerCategoryNameSQL
	if q.MarketCategoryID > 0 {
		betNoSQL = "b.bet_no"
		groupBet = ", b.bet_no"
		nameSQL = ledgerItemNameSQL
	}
	projection := fmt.Sprintf(`b.game_id,
       COALESCE(m.bet_market_id, b.market_type_id) AS market_category_id,
       %s AS bet_no,
       %s AS category_name,
       COUNT(b.id) AS bet_count,
       COUNT(legacy.acc_id) AS missing_share_snapshot_count,
       COALESCE(SUM(b.total_money), 0) AS bet_money,
       COALESCE(SUM(b.profit_money), 0) AS member_result,
       COALESCE(SUM(b.water_money), 0) AS member_water,
       COALESCE(SUM(rp.hold_turnover), 0) AS parent_hold_to,
       COALESCE(SUM(rp.profit_turnover), 0) AS parent_profit_to,
       COALESCE(SUM(rp.profit), 0) AS parent_profit,
       COALESCE(SUM(rp.total_profit), 0) AS parent_total_profit,
       COALESCE(SUM(rp.commission_diff), 0) AS parent_commission,
       COALESCE(SUM(rp.odds_diff), 0) AS parent_odds_diff,
       COALESCE(SUM(sp.hold_rate * b.total_money / 100), 0) AS parent_hold_money,
       COALESCE(SUM(b.total_money), 0) AS child_hold_to,
       COALESCE(SUM(b.profit_money + b.water_money), 0) AS child_profit_to,
       MIN(owner_level.parent_level) AS parent_level`, betNoSQL, nameSQL)
	sql, args, err := s.ledgerSQL(ctx, viewer, target, q, from, to, projection)
	if err != nil {
		return nil, err
	}
	sql += " GROUP BY b.game_id, COALESCE(m.bet_market_id, b.market_type_id)" + groupBet + " ORDER BY 1, 2, 3"

	var rows []struct {
		GameID           int             `gorm:"column:game_id"`
		MarketCategoryID int             `gorm:"column:market_category_id"`
		BetNo            int             `gorm:"column:bet_no"`
		CategoryName     string          `gorm:"column:category_name"`
		BetCount         int64           `gorm:"column:bet_count"`
		MissingSnapshots int64           `gorm:"column:missing_share_snapshot_count"`
		BetMoney         decimal.Decimal `gorm:"column:bet_money"`
		MemberResult     decimal.Decimal `gorm:"column:member_result"`
		MemberWater      decimal.Decimal `gorm:"column:member_water"`
		ParentHoldTO     decimal.Decimal `gorm:"column:parent_hold_to"`
		ParentProfitTO   decimal.Decimal `gorm:"column:parent_profit_to"`
		ParentProfit     decimal.Decimal `gorm:"column:parent_profit"`
		ParentTotal      decimal.Decimal `gorm:"column:parent_total_profit"`
		ParentCommission decimal.Decimal `gorm:"column:parent_commission"`
		ParentOddsDiff   decimal.Decimal `gorm:"column:parent_odds_diff"`
		ParentHoldMoney  decimal.Decimal `gorm:"column:parent_hold_money"`
		ChildHoldTO      decimal.Decimal `gorm:"column:child_hold_to"`
		ChildProfitTO    decimal.Decimal `gorm:"column:child_profit_to"`
		ParentLevel      int             `gorm:"column:parent_level"`
	}
	if err := s.db.WithContext(ctx).Raw(sql, args...).Scan(&rows).Error; err != nil {
		return nil, err
	}
	out := make([]ledgerScan, 0, len(rows))
	for _, row := range rows {
		out = append(out, ledgerScan{
			GameID:           row.GameID,
			MarketCategoryID: row.MarketCategoryID,
			BetNo:            row.BetNo,
			CategoryName:     row.CategoryName,
			raw: aggRow{
				BetCount:          row.BetCount,
				MissingSnapshots:  row.MissingSnapshots,
				BetMoney:          row.BetMoney,
				MemberResult:      row.MemberResult,
				MemberWater:       row.MemberWater,
				ParentHoldTO:      row.ParentHoldTO,
				ParentProfitTO:    row.ParentProfitTO,
				ParentProfit:      row.ParentProfit,
				ParentTotalProfit: row.ParentTotal,
				ParentCommission:  row.ParentCommission,
				ParentOddsDiff:    row.ParentOddsDiff,
				ParentHoldMoney:   row.ParentHoldMoney,
				ChildHoldTO:       row.ChildHoldTO,
				ChildProfitTO:     row.ChildProfitTO,
				ParentLevel:       row.ParentLevel,
			},
		})
	}
	return out, nil
}
