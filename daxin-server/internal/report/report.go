package report

import (
	"cmp"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"slices"
	"strconv"
	"strings"
	"time"

	betpkg "daxin-server/internal/bet"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 报表服务（W4）。契约取自真实站抓包 capture-evidence/line-report-lv1-20261210-204159：
// 请求参数 startDate/endDate/periodNo/reportType/settleStatus/gameIds/pageindex/pagesize/
// parentid/childtype/childlevel；响应 {"Status":1,"Data":{...}}，DataList 为对象数组。
// 列语义见 docs/design/w4-report-notes.md。

const (
	LevelCompany = 1
	LevelMember  = 11

	// 报表下级类型码（真实站取值）
	ChildTypeLine           = 1  // 代理线
	ChildTypeMemberAgg      = 2  // 直属会员汇总行（"账号[会员]"）
	ChildTypeMemberBet      = 5  // 注单报表的会员口径
	ChildTypeMember         = 6  // 会员
	ChildTypeLedgerCategory = 10 // 分类账玩法行；点击后仍请求分类账
	ChildTypeLedgerItem     = 12 // 分类账投注项；点击后进入注单明细

	DefaultPageSize = 100
	MaxPageSize     = 500
)

var (
	ErrForbidden = errors.New("无权查看该账号的报表")

	reportLocation = func() *time.Location {
		loc, err := time.LoadLocation("Asia/Shanghai")
		if err != nil {
			return time.FixedZone("Asia/Shanghai", 8*60*60)
		}
		return loc
	}()
)

// Num 以 JSON 数字输出金额（decimal 默认输出带引号字符串，与真实站不符）。
type Num decimal.Decimal

func (n Num) MarshalJSON() ([]byte, error) {
	return []byte(decimal.Decimal(n).String()), nil
}

func num(d decimal.Decimal) Num { return Num(d) }

// settleStatusSQL 返回精确状态条件。0、1、2 都要过滤；不能把 0 当成不限。
func settleStatusSQL(status int) (string, any) {
	return " AND b.settle_status = ?", status
}

func (n Num) add(other Num) Num { return num(decimal.Decimal(n).Add(decimal.Decimal(other))) }

// SummaryRow 一行报表。字段名与真实站 /Report/GetReportSummary 完全一致；
// 补货/跨盘/工资等后期功能的列首版恒为 0。
type SummaryRow struct {
	TradingBackendId int     `json:"TradingBackendId"`
	BackendId        int     `json:"BackendId"`
	CompanyId        int     `json:"CompanyId"`
	OrderNo          int     `json:"OrderNo"`
	ParentId         int64   `json:"ParentId"`
	ParentLevel      int     `json:"ParentLevel"`
	ChildId          int64   `json:"ChildId"`
	ChildAccount     *string `json:"ChildAccount"`
	ChildNickname    string  `json:"ChildNickname"`
	ChildLevel       int     `json:"ChildLevel"`
	ChildType        int     `json:"ChildType"`

	BetCount    int  `json:"BetCount"`
	MemberCount *int `json:"MemberCount"`

	// A positive count means the share amounts on this row are incomplete.
	MissingShareSnapshotCount int64 `json:"MissingShareSnapshotCount,omitempty"`

	BetMoney          Num `json:"BetMoney"`
	MemberBetMoney    Num `json:"MemberBetMoney"`
	MemberResultMoney Num `json:"MemberResultMoney"`
	MemberWaterMoney  Num `json:"MemberWaterMoney"`
	MemberProfitMoney Num `json:"MemberProfitMoney"`

	ChildHoldMoney             Num `json:"ChildHoldMoney"`
	ChildHoldMoneyTurnOver     Num `json:"ChildHoldMoneyTurnOver"`
	ChildHoldMoneyTurnOverRate Num `json:"ChildHoldMoneyTurnOverRate"`
	ChildProfitMoney           Num `json:"ChildProfitMoney"`
	ChildProfitMoneyTurnOver   Num `json:"ChildProfitMoneyTurnOver"`
	ChildOddsDiffMoney         Num `json:"ChildOddsDiffMoney"`
	EarnOddsDiffMoney          Num `json:"EarnOddsDiffMoney"`

	ParentHoldMoney           Num `json:"ParentHoldMoney"`
	ParentHoldMoneyRate       Num `json:"ParentHoldMoneyRate"`
	ParentDiffWaterMoney      Num `json:"ParentDiffWaterMoney"`
	ParentProfitMoney         Num `json:"ParentProfitMoney"`
	ParentTotalProfitMoney    Num `json:"ParentTotalProfitMoney"`
	ParentHoldMoneyTurnOver   Num `json:"ParentHoldMoneyTurnOver"`
	ParentProfitMoneyTurnOver Num `json:"ParentProfitMoneyTurnOver"`
	ParentOddsDiffMoney       Num `json:"ParentOddsDiffMoney"`

	BackendHoldMoney     Num `json:"BackendHoldMoney"`
	BackendProfitMoney   Num `json:"BackendProfitMoney"`
	BackendOddsDiffMoney Num `json:"BackendOddsDiffMoney"`

	ActualHoldRateProfitMoney Num `json:"ActualHoldRateProfitMoney"`
	ActualHoldRateHoldRate    Num `json:"ActualHoldRateHoldRate"`
	ActualHoldRateHoldMoney   Num `json:"ActualHoldRateHoldMoney"`

	ParentProfitMoneyFix  Num `json:"ParentProfitMoneyFix"`
	ParentProfitMoneyRate Num `json:"ParentProfitMoneyRate"`

	TradingBackendAward               Num `json:"TradingBackendAward"`
	TradingBackendWaterMoney          Num `json:"TradingBackendWaterMoney"`
	TradingBackendTotalProfitMoney    Num `json:"TradingBackendTotalProfitMoney"`
	SelfSellAward                     Num `json:"SelfSellAward"`
	SelfSellEarnWater                 Num `json:"SelfSellEarnWater"`
	SelfOddsDiffMoneyReturn           Num `json:"SelfOddsDiffMoneyReturn"`
	TradingBackendPayRate             Num `json:"TradingBackendPayRate"`
	TradingBackendProfitMoneyTurnOver Num `json:"TradingBackendProfitMoneyTurnOver"`
	TradingBackendOddsDiffMoney       Num `json:"TradingBackendOddsDiffMoney"`
	ParentSellRewardMoney             Num `json:"ParentSellRewardMoney"`
	ParentSellWaterMoney              Num `json:"ParentSellWaterMoney"`

	TotalResult Num `json:"TotalResult"`

	ChildExtraWaterMoney Num `json:"ChildExtraWaterMoney"`
	ChildSalaryMoney     Num `json:"ChildSalaryMoney"`
	ChildCostMoney       Num `json:"ChildCostMoney"`

	ParentCrossHoldRate   Num `json:"ParentCrossHoldRate"`
	ParentCrossHoldMoney  Num `json:"ParentCrossHoldMoney"`
	ParentCrossHoldProfit Num `json:"ParentCrossHoldProfit"`
}

// PathNode 报表面包屑节点。
type PathNode struct {
	IsLink     int    `json:"IsLink"`
	NodeName   string `json:"NodeName"`
	NodeId     int64  `json:"NodeId"`
	NodeLevel  int    `json:"NodeLevel"`
	ReportType int    `json:"ReportType"`
	ChildType  int    `json:"ChildType"`
}

type PathInfo struct {
	ReportName string     `json:"ReportName"`
	NodeList   []PathNode `json:"NodeList"`
}

type SummaryData struct {
	PathInfo        PathInfo     `json:"PathInfo"`
	DataList        []SummaryRow `json:"DataList"`
	ParentLevel     int          `json:"ParentLevel"`
	ChildLevel      int          `json:"ChildLevel"`
	PageIndex       int          `json:"PageIndex"`
	PageCount       int          `json:"PageCount"`
	PageSize        int          `json:"PageSize"`
	RecordCount     int          `json:"RecordCount"`
	ViewDetail      int          `json:"ViewDetail"`
	IsAllowOverOdds int          `json:"IsAllowOverOdds"`
	IsOddsDiff      int          `json:"IsOddsDiff"`
	LevelPath       any          `json:"LevelPath"`
}

// Account 报表用到的账户最小信息。
type Account struct {
	MemberID int64  `gorm:"column:member_id"`
	Account  string `gorm:"column:account"`
	Nickname string `gorm:"column:nickname"`
	ParentID int64  `gorm:"column:parent_id"`
	Level    int    `gorm:"column:member_level"`
}

// Query 报表请求参数（真实站命名）。
type Query struct {
	StartDate  string
	EndDate    string
	PeriodNo   int64
	ReportType int
	// SettleStatus 精确过滤注单：0 未结、1 已结、2 注销。0 不是“不限”。
	// HTTP 省略该参数时 parseQuery 默认 1。当前没有调用方需要全状态。
	SettleStatus int
	GameIDs      []int
	DetailGameID *int // 明细标签；nil 未指定，0 表示当前报表所选的全部游戏。
	PageIndex    int
	PageSize     int
	ParentID     int64 // 下钻目标；0 = 当前查看者
	BranchID     int64 // Historical agent line; narrows a drill-down, never grants access.
	BranchLevel  int   // Placement level of BranchID, independent of the current table's ChildLevel.
	ChildType    int
	ChildLevel   int
	Admin        bool // 管理令牌访问，跳过下级权限校验
	// MarketCategoryID 分类账下钻。0 表示按玩法分类汇总；大于 0 时只展开该玩法的投注项。
	MarketCategoryID int
	BetNo            int

	IncludeMissingSnapshot bool // Preserve the diagnostic portion of a selected mixed row.
}

type Service struct {
	db *gorm.DB
}

func NewService(db *gorm.DB) *Service {
	return &Service{db: db}
}

// CompanyViewer 公司/总控视角的虚拟查看者（管理端无具体账户）。
func CompanyViewer() Account {
	return Account{MemberID: 0, Level: LevelCompany, Account: "公司"}
}

func (s *Service) Account(ctx context.Context, memberID int64) (Account, error) {
	var acc Account
	err := s.db.WithContext(ctx).
		Raw(`SELECT member_id, account, nickname, parent_id, member_level FROM accounts WHERE member_id = ?`, memberID).
		Scan(&acc).Error
	if err != nil {
		return Account{}, err
	}
	if acc.MemberID == 0 {
		return Account{}, fmt.Errorf("账号 %d 不存在", memberID)
	}
	return acc, nil
}

// AccountByName 按账号名查（sim 桥接 cookie 的 id 可能与本地库不同）。
func (s *Service) AccountByName(ctx context.Context, name string) (Account, error) {
	var acc Account
	err := s.db.WithContext(ctx).
		Raw(`SELECT member_id, account, nickname, parent_id, member_level FROM accounts WHERE account = ?`, name).
		Scan(&acc).Error
	if err != nil {
		return Account{}, err
	}
	if acc.MemberID == 0 {
		return Account{}, fmt.Errorf("账号 %s 不存在", name)
	}
	return acc, nil
}

// isDescendant 判断 id 是否为 ancestorID 的下级（含间接）。
func (s *Service) isDescendant(ctx context.Context, ancestorID, id int64) (bool, error) {
	if ancestorID == id {
		return true, nil
	}
	cur := id
	for i := 0; i < 20; i++ {
		var acc Account
		if err := s.db.WithContext(ctx).
			Raw(`SELECT member_id, parent_id, member_level FROM accounts WHERE member_id = ?`, cur).
			Scan(&acc).Error; err != nil {
			return false, err
		}
		if acc.MemberID == 0 {
			return false, nil
		}
		if acc.ParentID == ancestorID {
			return true, nil
		}
		if acc.ParentID == 0 {
			return false, nil
		}
		cur = acc.ParentID
	}
	return false, nil
}

func (s *Service) children(ctx context.Context, parentID int64) ([]Account, error) {
	var out []Account
	err := s.db.WithContext(ctx).
		Raw(`SELECT member_id, account, nickname, parent_id, member_level
		     FROM accounts WHERE parent_id = ? AND member_id <> 0 ORDER BY member_level, member_id`, parentID).
		Scan(&out).Error
	return out, err
}

// reportDays 查询天数上限：公司 45 天，中间层 30 天（site_settings 可配）。
func (s *Service) reportDays(ctx context.Context, level int) (int, error) {
	var row struct {
		CompanyDays int `gorm:"column:company_report_days"`
		MiddleDays  int `gorm:"column:middle_report_days"`
	}
	err := s.db.WithContext(ctx).
		Raw(`SELECT company_report_days, middle_report_days FROM site_settings WHERE id = 1`).Scan(&row).Error
	if err != nil {
		return 0, err
	}
	if row.CompanyDays == 0 {
		row.CompanyDays = 45
	}
	if row.MiddleDays == 0 {
		row.MiddleDays = 30
	}
	if level <= LevelCompany {
		return row.CompanyDays, nil
	}
	return row.MiddleDays, nil
}

// parseRange 解析日期区间（含首尾两天），返回 [from, toExclusive)。
// 业务日口径与会员账本一致：04:00 前的注单归前一业务日
// （真实站证据 h5-visual-real-e5-20261209：03:08/03:25 注单归在 12-08）。
func parseRange(startDate, endDate string) (time.Time, time.Time, error) {
	loc := reportLocation
	now := time.Now()
	if startDate == "" {
		startDate = businessReportDay(now)
	}
	if endDate == "" {
		endDate = businessReportDay(now)
	}
	from, err := time.ParseInLocation("2006-1-2", startDate, loc)
	if err != nil {
		return time.Time{}, time.Time{}, fmt.Errorf("开始日期格式错误")
	}
	end, err := time.ParseInLocation("2006-1-2", endDate, loc)
	if err != nil {
		return time.Time{}, time.Time{}, fmt.Errorf("结束日期格式错误")
	}
	if end.Before(from) {
		return time.Time{}, time.Time{}, fmt.Errorf("结束日期早于开始日期")
	}
	return from.Add(businessDayShift), end.AddDate(0, 0, 1).Add(businessDayShift), nil
}

// businessDayShift 业务日起点偏移：00:00-04:00 计入前一业务日。
const businessDayShift = 4 * time.Hour

func businessReportDay(t time.Time) string {
	return t.In(reportLocation).Add(-businessDayShift).Format("2006-01-02")
}

// displayReportDay matches the platform's yyyy-M-d member-summary values
// (for example 2026-12-9). Detail timestamps remain zero-padded.
func displayReportDay(reportDay string) string {
	day, err := time.Parse("2006-01-02", reportDay)
	if err != nil {
		return reportDay
	}
	return fmt.Sprintf("%d-%d-%d", day.Year(), int(day.Month()), day.Day())
}

func (s *Service) checkRange(ctx context.Context, level int, from, to time.Time) error {
	days, err := s.reportDays(ctx, level)
	if err != nil {
		return err
	}
	if int(to.Sub(from).Hours()/24) > days {
		return fmt.Errorf("查询天数超过上限（%d 天）", days)
	}
	return nil
}

// aggRow 子树聚合的中间结果。
type aggRow struct {
	RootID            int64 `gorm:"column:root_id"`
	RootLevel         int   `gorm:"column:root_level"`
	ParentLevel       int   `gorm:"column:parent_level"`
	Account           string
	Nickname          string
	BetCount          int64           `gorm:"column:bet_count"`
	MissingSnapshots  int64           `gorm:"column:missing_share_snapshot_count"`
	BetMoney          decimal.Decimal `gorm:"column:bet_money"`
	MemberResult      decimal.Decimal `gorm:"column:member_result"`
	MemberWater       decimal.Decimal `gorm:"column:member_water"`
	ParentHoldTO      decimal.Decimal `gorm:"column:parent_hold_to"`
	ParentProfitTO    decimal.Decimal `gorm:"column:parent_profit_to"`
	ParentProfit      decimal.Decimal `gorm:"column:parent_profit"`
	ParentTotalProfit decimal.Decimal `gorm:"column:parent_total_profit"`
	ParentCommission  decimal.Decimal `gorm:"column:parent_commission"`
	ParentOddsDiff    decimal.Decimal `gorm:"column:parent_odds_diff"`
	ParentHoldMoney   decimal.Decimal `gorm:"column:parent_hold_money"`
	ChildHoldTO       decimal.Decimal `gorm:"column:child_hold_to"`
	ChildProfitTO     decimal.Decimal `gorm:"column:child_profit_to"`
}

type reportBranch struct {
	id    int64
	level int
}

const missingSnapshot = `NOT EXISTS (SELECT 1 FROM bet_shares snapshot WHERE snapshot.bet_id = b.id)`

func (q Query) reportBranchScope() (string, []any) {
	if q.BranchID <= 0 {
		return "", nil
	}
	filter := `EXISTS (
    SELECT 1 FROM bet_shares line WHERE line.bet_id = b.id AND line.member_id = ? AND line.level BETWEEN 2 AND 10`
	args := []any{q.BranchID}
	level := q.BranchLevel
	// On entry to a selected line, childlevel can identify that row. Deeper
	// requests carry branchlevel separately because childlevel changes to 11.
	if level == 0 && q.ChildType == ChildTypeLine && q.ParentID == q.BranchID &&
		q.ChildLevel > LevelCompany && q.ChildLevel < LevelMember {
		level = q.ChildLevel
	}
	if level != 0 {
		filter += " AND line.level = ?"
		args = append(args, level)
	}
	filter += ")"
	if !q.mixedBranch() {
		return " AND " + filter, args
	}
	// Missing snapshots can only follow the selected current line at its exact
	// level. The outer query still enforces its ordinary viewer and target scope.
	return " AND (" + filter + " OR (" + missingSnapshot + ` AND b.member_id IN (
	    WITH RECURSIVE current_line(member_id) AS (
	        SELECT member_id FROM accounts WHERE member_id = ? AND member_level = ?
	        UNION
	        SELECT a.member_id FROM accounts a JOIN current_line l ON a.parent_id = l.member_id
	        WHERE a.member_id <> 0
	    )
	    SELECT member_id FROM current_line
	)))`, append(args, q.BranchID, q.BranchLevel)
}

func (q Query) mixedBranch() bool {
	return q.IncludeMissingSnapshot && q.BranchID > 0 && q.BranchLevel > LevelCompany && q.BranchLevel < LevelMember
}

// The bet_share_results primary key is (bet_id, level). Resolve ownership in
// bet_shares first; an account's current level is not a settlement join key.
const joinReportOwner = `LEFT JOIN LATERAL (
    SELECT level, hold_rate FROM bet_shares
    WHERE bet_id = b.id AND member_id = ? AND level BETWEEN 1 AND 10
    ORDER BY level LIMIT 1
) sp ON TRUE`

func (s *Service) aggSubtrees(ctx context.Context, viewer, target Account, q Query, from, to time.Time) (map[reportBranch]aggRow, PathInfo, error) {
	legacyOK, err := s.canUseLegacyTree(ctx, viewer, target, q)
	if err != nil {
		return nil, PathInfo{}, err
	}
	// The legacy tree is only for wholly missing snapshots. Never attach any
	// share result to those diagnostic rows, even if a result survived.
	args := []any{target.MemberID, legacyOK && (q.BranchID <= 0 || q.mixedBranch()), target.MemberID, target.MemberID, target.Level, from, to}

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
	groupID := "COALESCE(legacy.root_id, child.member_id, b.member_id)"
	groupLevel := "COALESCE(legacy.root_level, child.level, 11)"
	directOnly := ""
	if q.lineMembers() || q.ChildType == ChildTypeLine {
		groupID, groupLevel = "b.member_id", "11::int"
	} else if q.ChildType == ChildTypeMemberAgg {
		directOnly = " AND branch.level = 11"
	}
	legacy := `
WITH RECURSIVE legacy AS (
    SELECT a.member_id AS root_id, a.member_level AS root_level, a.member_id AS acc_id
    FROM accounts a WHERE a.parent_id = ? AND a.member_id <> 0 AND a.member_id <> a.parent_id AND ?
    UNION
    SELECT l.root_id, l.root_level, a.member_id
    FROM accounts a JOIN legacy l ON a.parent_id = l.acc_id WHERE a.member_id <> 0 AND a.member_id <> ?
)
`
	selectTotals := `
SELECT branch.id AS root_id, branch.level AS root_level, MIN(branch.parent_level) AS parent_level,
       MAX(a.account) AS account, MAX(a.nickname) AS nickname,
       COUNT(b.id) AS bet_count,
       COUNT(legacy.acc_id) AS missing_share_snapshot_count,
       COALESCE(SUM(b.total_money), 0)   AS bet_money,
       COALESCE(SUM(b.profit_money), 0)  AS member_result,
       COALESCE(SUM(b.water_money), 0)   AS member_water,
       COALESCE(SUM(rp.hold_turnover), 0)    AS parent_hold_to,
       COALESCE(SUM(rp.profit_turnover), 0)  AS parent_profit_to,
       COALESCE(SUM(rp.profit), 0)           AS parent_profit,
       COALESCE(SUM(rp.total_profit), 0)     AS parent_total_profit,
       COALESCE(SUM(rp.commission_diff), 0)  AS parent_commission,
       COALESCE(SUM(rp.odds_diff), 0)        AS parent_odds_diff,
       COALESCE(SUM(sp.hold_rate * b.total_money / 100), 0) AS parent_hold_money,
       COALESCE(SUM(CASE WHEN branch.level = 11 THEN b.total_money ELSE rc.hold_turnover END), 0) AS child_hold_to,
       COALESCE(SUM(CASE WHEN branch.level = 11 THEN b.profit_money + b.water_money ELSE rc.profit_turnover END), 0) AS child_profit_to
`
	matched := fmt.Sprintf(`
FROM bets b `+joinReportOwner+`
LEFT JOIN legacy ON legacy.acc_id = b.member_id AND sp.level IS NULL AND `+missingSnapshot+`
LEFT JOIN LATERAL (
    SELECT member_id, level FROM bet_shares
    WHERE bet_id = b.id AND level > sp.level AND level < 11
    ORDER BY level LIMIT 1
) child ON TRUE
CROSS JOIN LATERAL (
    SELECT %s AS id, %s AS level, COALESCE(sp.level, ?) AS parent_level
) branch
LEFT JOIN accounts a ON a.member_id = branch.id
LEFT JOIN bet_share_results rp ON rp.bet_id = b.id AND rp.level = sp.level
LEFT JOIN bet_share_results rc ON rc.bet_id = b.id AND rc.level = child.level
WHERE b.created_at >= ? AND b.created_at < ? AND (sp.level IS NOT NULL OR legacy.acc_id IS NOT NULL)%s%s%s%s%s`,
		groupID, groupLevel, gameFilter, settleFilter, periodFilter, directOnly, viewerFilter)

	if len(q.GameIDs) > 0 {
		args = append(args, q.GameIDs)
	}
	args = append(args, settleArg)
	if q.PeriodNo != 0 {
		args = append(args, strconv.FormatInt(q.PeriodNo, 10))
	}
	if !q.Admin && viewer.MemberID != target.MemberID {
		args = append(args, viewer.MemberID)
	}
	branchScope, branchArgs := q.reportBranchScope()
	matched += branchScope
	args = append(args, branchArgs...)

	var rows []aggRow
	if err := s.db.WithContext(ctx).Raw(legacy+selectTotals+matched+" GROUP BY 1, 2", args...).Scan(&rows).Error; err != nil {
		return nil, PathInfo{}, err
	}
	out := make(map[reportBranch]aggRow, len(rows))
	for _, r := range rows {
		out[reportBranch{r.RootID, r.RootLevel}] = r
	}
	path, err := s.reportPath(ctx, viewer, target, q, false,
		legacy+"SELECT b.id, b.member_id, sp.level"+matched+" AND sp.level IS NOT NULL", args)
	return out, path, err
}

func (q Query) lineMembers() bool {
	// The UI sends the source table's ChildLevel. A mixed table's member
	// subtotal covers direct members only, unlike the whole-line table.
	return q.ChildType == ChildTypeMemberAgg && (q.ChildLevel == LevelMember || q.ChildLevel == 0)
}

// Summary GET /Report/GetReportSummary
func (s *Service) Summary(ctx context.Context, viewer Account, q Query) (*SummaryData, error) {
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
	agg, path, err := s.aggSubtrees(ctx, viewer, target, q, from, to)
	if err != nil {
		return nil, err
	}
	branches := make(map[reportBranch]Account, len(agg))
	historicalIDs := make(map[int64]bool, len(agg))
	for key, r := range agg {
		name := r.Account
		if name == "" {
			name = strconv.FormatInt(key.id, 10)
		}
		branches[key] = Account{MemberID: key.id, Level: key.level, Account: name, Nickname: r.Nickname}
		historicalIDs[key.id] = true
	}
	if !q.lineMembers() && q.ChildType != ChildTypeLine && q.BranchID <= 0 {
		current, err := s.canUseLegacyTree(ctx, viewer, target, q)
		if err != nil {
			return nil, err
		}
		if current {
			children, err := s.children(ctx, target.MemberID)
			if err != nil {
				return nil, err
			}
			for _, ch := range children {
				if !historicalIDs[ch.MemberID] && (ch.Level == LevelMember || q.ChildType != ChildTypeMemberAgg) {
					branches[reportBranch{ch.MemberID, ch.Level}] = ch
				}
			}
		}
	}
	var agents, members []reportBranch
	for key := range branches {
		if key.level == LevelMember {
			members = append(members, key)
		} else {
			agents = append(agents, key)
		}
	}
	byLevelAndID := func(a, b reportBranch) int {
		if a.level != b.level {
			return cmp.Compare(a.level, b.level)
		}
		return cmp.Compare(a.id, b.id)
	}
	slices.SortFunc(agents, byLevelAndID)
	slices.SortFunc(members, byLevelAndID)
	childLevel := LevelMember
	if len(agents) > 0 {
		childLevel = agents[0].level
	}
	parentLevel := target.Level
	for _, r := range agg {
		parentLevel = r.ParentLevel
		break
	}
	for _, r := range agg {
		if r.ParentLevel != parentLevel {
			parentLevel = target.Level
			break
		}
	}

	data := &SummaryData{
		PathInfo:    path,
		ParentLevel: parentLevel,
		ChildLevel:  childLevel,
		ViewDetail:  1,
		IsOddsDiff:  boolInt(childLevel < LevelMember),
	}

	// childtype=1：整条线聚合成一行（"账号[会员]"），与真实站下钻一致
	rows := make([]SummaryRow, 0, len(agents)+len(members))
	if q.ChildType == ChildTypeLine {
		sum := sumAggs(agg)
		row := s.buildRow(target, target, ChildTypeMemberAgg, LevelMember, sum, target.Account+"[会员]", target.Nickname, parentLevel)
		rows = []SummaryRow{row}
		rows[0].ChildHoldMoneyTurnOverRate = oneNum()
	}

	// 每个直属下级一行：代理线 ChildType=1，会员 ChildType=6
	for _, key := range agents {
		ch := branches[key]
		row := s.buildRow(target, ch, ChildTypeLine, key.level, agg[key], ch.Account, ch.Nickname, parentLevel)
		rows = append(rows, row)
	}
	if len(members) > 0 && q.ChildType != ChildTypeLine {
		if len(agents) > 0 {
			// 直属会员单独汇总一行，避免与代理线行重复计算
			sum := aggRow{}
			for _, key := range members {
				sum = addAgg(sum, agg[key])
			}
			row := s.buildRow(target, target, ChildTypeMemberAgg, LevelMember, sum, target.Account+"[会员]", target.Nickname, parentLevel)
			rows = append(rows, row)
		} else {
			for _, key := range members {
				m := branches[key]
				row := s.buildRow(target, m, ChildTypeMember, LevelMember, agg[key], m.Account, m.Nickname, parentLevel)
				rows = append(rows, row)
			}
		}
	}
	if q.ChildType != ChildTypeLine {
		fillTurnOverRates(rows)
	}
	page, pageIndex, pageSize, pageCount := reportPage(rows, q)
	start := (pageIndex - 1) * pageSize
	for i := range page {
		page[i].OrderNo = start + i + 1
	}
	data.DataList = page
	if len(page) > 0 {
		data.DataList = appendFooter(page, rows)
	}
	data.PageIndex, data.PageSize = pageIndex, pageSize
	data.RecordCount, data.PageCount = len(rows), pageCount
	return data, nil
}

// buildRow 把聚合结果组装成一行报表。
func (s *Service) buildRow(target, child Account, childType, childLevel int, agg aggRow, account, nickname string, parentLevel int) SummaryRow {
	if agg.ParentLevel != 0 {
		parentLevel = agg.ParentLevel
	}
	acc := account
	row := SummaryRow{
		OrderNo:                  0,
		ParentId:                 target.MemberID,
		ParentLevel:              parentLevel,
		ChildId:                  child.MemberID,
		ChildAccount:             &acc,
		ChildNickname:            nickname,
		ChildLevel:               childLevel,
		ChildType:                childType,
		BetCount:                 int(agg.BetCount),
		BetMoney:                 num(agg.BetMoney),
		MemberBetMoney:           num(agg.BetMoney),
		MemberResultMoney:        num(agg.MemberResult),
		MemberWaterMoney:         num(agg.MemberWater),
		MemberProfitMoney:        num(agg.MemberResult.Add(agg.MemberWater)),
		ChildHoldMoneyTurnOver:   num(agg.ChildHoldTO),
		ChildProfitMoneyTurnOver: num(agg.ChildProfitTO),
		ParentHoldMoney:          num(agg.ParentHoldMoney),
		ParentDiffWaterMoney:     num(agg.ParentCommission),
		ParentProfitMoney:        num(agg.ParentProfit),
		ParentTotalProfitMoney:   num(agg.ParentTotalProfit),
		ParentHoldMoneyTurnOver:  num(agg.ParentHoldTO),
		// 符号规则：本级缴上去为负（w4-report-notes 第二节）
		ParentProfitMoneyTurnOver: num(agg.ParentProfitTO.Neg()),
		ParentOddsDiffMoney:       num(agg.ParentOddsDiff),
		ParentProfitMoneyFix:      num(agg.ParentProfit),
		TotalResult:               num(agg.ParentProfit),

		MissingShareSnapshotCount: agg.MissingSnapshots,
	}
	if !agg.BetMoney.IsZero() {
		row.ParentHoldMoneyRate = num(agg.ParentHoldMoney.Div(agg.BetMoney))
	}
	return row
}

func fillTurnOverRates(rows []SummaryRow) {
	total := decimal.Zero
	for _, r := range rows {
		total = total.Add(decimal.Decimal(r.ChildHoldMoneyTurnOver))
	}
	if total.IsZero() {
		return
	}
	for i := range rows {
		rows[i].ChildHoldMoneyTurnOverRate = num(decimal.Decimal(rows[i].ChildHoldMoneyTurnOver).Div(total))
	}
}

func summaryTotal(rows []SummaryRow) SummaryRow {
	subtotal := SummaryRow{}
	for _, r := range rows {
		subtotal.BetCount += r.BetCount
		subtotal.MissingShareSnapshotCount += r.MissingShareSnapshotCount
		subtotal.BetMoney = num(decimal.Decimal(subtotal.BetMoney).Add(decimal.Decimal(r.BetMoney)))
		subtotal.MemberBetMoney = num(decimal.Decimal(subtotal.MemberBetMoney).Add(decimal.Decimal(r.MemberBetMoney)))
		subtotal.MemberResultMoney = num(decimal.Decimal(subtotal.MemberResultMoney).Add(decimal.Decimal(r.MemberResultMoney)))
		subtotal.MemberWaterMoney = num(decimal.Decimal(subtotal.MemberWaterMoney).Add(decimal.Decimal(r.MemberWaterMoney)))
		subtotal.MemberProfitMoney = num(decimal.Decimal(subtotal.MemberProfitMoney).Add(decimal.Decimal(r.MemberProfitMoney)))
		subtotal.ChildHoldMoneyTurnOver = num(decimal.Decimal(subtotal.ChildHoldMoneyTurnOver).Add(decimal.Decimal(r.ChildHoldMoneyTurnOver)))
		subtotal.ChildProfitMoneyTurnOver = num(decimal.Decimal(subtotal.ChildProfitMoneyTurnOver).Add(decimal.Decimal(r.ChildProfitMoneyTurnOver)))
		subtotal.ParentHoldMoney = num(decimal.Decimal(subtotal.ParentHoldMoney).Add(decimal.Decimal(r.ParentHoldMoney)))
		subtotal.ParentDiffWaterMoney = num(decimal.Decimal(subtotal.ParentDiffWaterMoney).Add(decimal.Decimal(r.ParentDiffWaterMoney)))
		subtotal.ParentProfitMoney = num(decimal.Decimal(subtotal.ParentProfitMoney).Add(decimal.Decimal(r.ParentProfitMoney)))
		subtotal.ParentTotalProfitMoney = num(decimal.Decimal(subtotal.ParentTotalProfitMoney).Add(decimal.Decimal(r.ParentTotalProfitMoney)))
		subtotal.ParentHoldMoneyTurnOver = num(decimal.Decimal(subtotal.ParentHoldMoneyTurnOver).Add(decimal.Decimal(r.ParentHoldMoneyTurnOver)))
		subtotal.ParentProfitMoneyTurnOver = num(decimal.Decimal(subtotal.ParentProfitMoneyTurnOver).Add(decimal.Decimal(r.ParentProfitMoneyTurnOver)))
		subtotal.ParentOddsDiffMoney = num(decimal.Decimal(subtotal.ParentOddsDiffMoney).Add(decimal.Decimal(r.ParentOddsDiffMoney)))
		subtotal.TotalResult = num(decimal.Decimal(subtotal.TotalResult).Add(decimal.Decimal(r.TotalResult)))
	}
	return subtotal
}

func appendFooter(page, rows []SummaryRow) []SummaryRow {
	subtotal := summaryTotal(page)
	total := summaryTotal(rows)
	total.TotalResult = num(decimal.Zero)
	return append(slices.Clip(page), subtotal, total)
}

func (s *Service) pathInfo(ctx context.Context, target Account) PathInfo {
	info := PathInfo{ReportName: "报表", NodeList: []PathNode{}}
	if target.MemberID == 0 {
		return info
	}
	var chain []PathNode
	cur := target
	for i := 0; i < 20 && cur.MemberID != 0; i++ {
		childType := ChildTypeLine
		if cur.Level == LevelMember {
			childType = ChildTypeMember
		}
		chain = append([]PathNode{{
			IsLink:     1,
			NodeName:   cur.Account,
			NodeId:     cur.MemberID,
			NodeLevel:  cur.Level,
			ReportType: 0,
			ChildType:  childType,
		}}, chain...)
		if cur.ParentID == 0 {
			break
		}
		acc, err := s.Account(ctx, cur.ParentID)
		if err != nil {
			break
		}
		cur = acc
	}
	if len(chain) > 0 {
		chain[len(chain)-1].IsLink = 0
	}
	info.NodeList = chain
	return info
}

func (s *Service) reportPath(ctx context.Context, viewer, target Account, q Query, detail bool, matched string, args []any) (PathInfo, error) {
	info := PathInfo{ReportName: "报表", NodeList: []PathNode{}}
	if target.MemberID == 0 {
		return info, nil
	}
	// Use only paths of bets admitted by the report filters. If multiple paths
	// remain, no single breadcrumb can accurately describe the result.
	var paths []struct{ Nodes string }
	err := s.db.WithContext(ctx).Raw(`WITH matched AS (`+matched+`)
		SELECT DISTINCT path.nodes::text AS nodes FROM matched m
		CROSS JOIN LATERAL (
		    SELECT jsonb_agg(jsonb_build_object(
		        'NodeId', sh.member_id, 'NodeLevel', sh.level,
		        'NodeName', COALESCE(a.account, sh.member_id::text)) ORDER BY sh.level) AS nodes
		    FROM (
		        SELECT member_id, level FROM bet_shares
		        WHERE bet_id = m.id AND level BETWEEN 2 AND LEAST(m.level, 10)
		        UNION ALL
		        SELECT m.member_id, 11 WHERE m.level = 11
		          AND EXISTS (SELECT 1 FROM bet_shares WHERE bet_id = m.id)
		    ) sh LEFT JOIN accounts a ON a.member_id = sh.member_id
		    WHERE (? OR sh.level >= COALESCE((
		          SELECT v.level FROM bet_shares v WHERE v.bet_id = m.id AND v.member_id = ?
		          ORDER BY v.level LIMIT 1), 12))
		) path WHERE path.nodes IS NOT NULL LIMIT 2`,
		append(slices.Clip(args), q.Admin, viewer.MemberID)...).Scan(&paths).Error
	if err != nil {
		return PathInfo{}, err
	}
	switch len(paths) {
	case 0:
		if q.BranchID > 0 {
			return info, nil
		}
		info = s.pathInfo(ctx, target)
	case 1:
		if err := json.Unmarshal([]byte(paths[0].Nodes), &info.NodeList); err != nil {
			return PathInfo{}, err
		}
		for i := range info.NodeList {
			node := &info.NodeList[i]
			node.IsLink = boolInt(i < len(info.NodeList)-1)
			node.ChildType = ChildTypeLine
			if node.NodeLevel == LevelMember {
				node.ChildType = ChildTypeMember
			}
		}
	default:
		return info, nil
	}
	if q.Admin {
		if detail && q.BranchID > 0 && target.Level == LevelMember {
			info.NodeList[len(info.NodeList)-1].IsLink = 1
		}
		return info, nil
	}
	for i, node := range info.NodeList {
		if node.NodeId == viewer.MemberID {
			info.NodeList = info.NodeList[i:]
			break
		}
	}
	nodes := info.NodeList
	if len(nodes) == 0 || nodes[0].NodeId != viewer.MemberID {
		info.NodeList = []PathNode{}
		return info, nil
	}
	nodes[0].ChildType = 0
	for i := range nodes {
		nodes[i].ReportType = q.ReportType
	}
	last := &nodes[len(nodes)-1]
	if detail && target.Level == LevelMember {
		last.IsLink = 1
		last.ChildType = ChildTypeMember
		if len(nodes) > 2 {
			nodes[len(nodes)-2].ChildType = ChildTypeMemberAgg
		}
	} else if target.Level == LevelMember && len(nodes) > 1 {
		last.ChildType = ChildTypeLine
	} else if q.ChildType == ChildTypeMemberAgg {
		last.IsLink = 1
	}
	return info, nil
}

// MemberSummaryRow 会员日报行（/Report/GetReportMemberSummary）。
type MemberSummaryRow struct {
	ReportDay           string `json:"ReportDay"`
	PeriodNo            int64  `json:"PeriodNo"`
	BetCount            int    `json:"BetCount"`
	BetMoney            Num    `json:"BetMoney"`
	MemberDiffOddsAward Num    `json:"MemberDiffOddsAward"`
	MemberResultMoney   Num    `json:"MemberResultMoney"`
	MemberWaterMoney    Num    `json:"MemberWaterMoney"`
	MemberProfitMoney   Num    `json:"MemberProfitMoney"`
	ChildType           int    `json:"ChildType"`

	MissingShareSnapshotCount int64 `json:"MissingShareSnapshotCount,omitempty"`
}

type MemberSummaryData struct {
	DataList    []MemberSummaryRow `json:"DataList"`
	PathInfo    PathInfo           `json:"PathInfo"`
	PageIndex   int                `json:"PageIndex"`
	PageCount   int                `json:"PageCount"`
	PageSize    int                `json:"PageSize"`
	RecordCount int                `json:"RecordCount"`
}

// MemberSummary GET /Report/GetReportMemberSummary：按日期汇总单个会员；periodNo 只过滤，不再拆分日期行。
func (s *Service) MemberSummary(ctx context.Context, viewer Account, q Query) (*MemberSummaryData, error) {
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
	filter, scopeArgs, err := s.memberReportScope(ctx, viewer, target, q)
	if err != nil {
		return nil, err
	}
	selectTotals := `SELECT to_char((b.created_at AT TIME ZONE 'Asia/Shanghai') - interval '4 hours', 'YYYY-MM-DD') AS report_day,
	               MIN(COALESCE(NULLIF(b.period_no, '')::bigint, 0)) AS period_no,
	               COUNT(*) AS bet_count,
	               COUNT(*) FILTER (WHERE ` + missingSnapshot + `) AS missing_share_snapshot_count,
	               COALESCE(SUM(b.total_money), 0) AS bet_money,
	               COALESCE(SUM(b.profit_money), 0) AS member_result,
	               COALESCE(SUM(b.water_money), 0) AS member_water`
	matched := ` FROM bets b ` + joinReportOwner + `
	        WHERE b.member_id = ? AND b.created_at >= ? AND b.created_at < ?` + filter
	args := append([]any{viewer.MemberID, target.MemberID, from, to}, scopeArgs...)
	settleSQL, settleArg := settleStatusSQL(q.SettleStatus)
	matched += settleSQL
	args = append(args, settleArg)
	if len(q.GameIDs) > 0 {
		matched += " AND b.game_id IN ?"
		args = append(args, q.GameIDs)
	}
	if q.PeriodNo != 0 {
		matched += " AND b.period_no = ?"
		args = append(args, strconv.FormatInt(q.PeriodNo, 10))
	}
	var raw []struct {
		ReportDay    string          `gorm:"column:report_day"`
		PeriodNo     int64           `gorm:"column:period_no"`
		BetCount     int             `gorm:"column:bet_count"`
		BetMoney     decimal.Decimal `gorm:"column:bet_money"`
		MemberResult decimal.Decimal `gorm:"column:member_result"`
		MemberWater  decimal.Decimal `gorm:"column:member_water"`

		MissingSnapshots int64 `gorm:"column:missing_share_snapshot_count"`
	}
	if err := s.db.WithContext(ctx).Raw(selectTotals+matched+" GROUP BY 1 ORDER BY 1 DESC", args...).Scan(&raw).Error; err != nil {
		return nil, err
	}
	path, err := s.reportPath(ctx, viewer, target, q, false, "SELECT b.id, b.member_id, 11 AS level"+matched, args)
	if err != nil {
		return nil, err
	}
	rows := make([]MemberSummaryRow, 0, len(raw))
	for _, r := range raw {
		rows = append(rows, MemberSummaryRow{
			ReportDay:         displayReportDay(r.ReportDay),
			PeriodNo:          r.PeriodNo,
			BetCount:          r.BetCount,
			BetMoney:          num(r.BetMoney),
			MemberResultMoney: num(r.MemberResult),
			MemberWaterMoney:  num(r.MemberWater),
			MemberProfitMoney: num(r.MemberResult.Add(r.MemberWater)),
			ChildType:         ChildTypeMemberBet,

			MissingShareSnapshotCount: r.MissingSnapshots,
		})
	}
	page, pageIndex, pageSize, pageCount := reportPage(rows, q)
	if len(page) > 0 {
		subtotal := memberSummaryTotal(page, "小计")
		total := memberSummaryTotal(rows, "总计")
		page = append(slices.Clip(page), subtotal, total)
	}
	return &MemberSummaryData{
		DataList:    page,
		PathInfo:    path,
		PageIndex:   pageIndex,
		PageSize:    pageSize,
		PageCount:   pageCount,
		RecordCount: len(rows),
	}, nil
}

func memberSummaryTotal(rows []MemberSummaryRow, label string) MemberSummaryRow {
	total := MemberSummaryRow{ReportDay: label}
	for _, row := range rows {
		total.BetCount += row.BetCount
		total.MissingShareSnapshotCount += row.MissingShareSnapshotCount
		total.BetMoney = total.BetMoney.add(row.BetMoney)
		total.MemberResultMoney = total.MemberResultMoney.add(row.MemberResultMoney)
		total.MemberWaterMoney = total.MemberWaterMoney.add(row.MemberWaterMoney)
		total.MemberProfitMoney = total.MemberProfitMoney.add(row.MemberProfitMoney)
		total.MemberDiffOddsAward = total.MemberDiffOddsAward.add(row.MemberDiffOddsAward)
	}
	return total
}

func (s *Service) resolveTarget(ctx context.Context, viewer Account, q Query) (Account, error) {
	if q.ParentID == 0 || q.ParentID == viewer.MemberID {
		return viewer, nil
	}
	acc, err := s.Account(ctx, q.ParentID)
	if err != nil {
		return Account{}, err
	}
	ok, err := s.canUseLegacyTree(ctx, viewer, acc, q)
	if err != nil {
		return Account{}, err
	}
	if !ok {
		// This only admits navigation. Each report query still checks
		// ownership of every bet in its own filtered result set.
		err = s.db.WithContext(ctx).Raw(`SELECT EXISTS (
		    SELECT 1 FROM bet_shares v JOIN bets b ON b.id = v.bet_id
		    WHERE v.member_id = ? AND v.level BETWEEN 1 AND 10
		      AND (b.member_id = ? OR EXISTS (
		          SELECT 1 FROM bet_shares t WHERE t.bet_id = v.bet_id AND t.member_id = ? AND t.level > v.level))
		)`, viewer.MemberID, acc.MemberID, acc.MemberID).Scan(&ok).Error
		if err != nil {
			return Account{}, err
		}
		if !ok {
			return Account{}, ErrForbidden
		}
	}
	return acc, nil
}

func (s *Service) canUseLegacyTree(ctx context.Context, viewer, target Account, q Query) (bool, error) {
	if q.Admin || viewer.MemberID == target.MemberID {
		return true, nil
	}
	return s.isDescendant(ctx, viewer.MemberID, target.MemberID)
}

func (s *Service) memberReportScope(ctx context.Context, viewer, target Account, q Query) (string, []any, error) {
	var filter string
	var args []any
	if !q.Admin && viewer.MemberID != target.MemberID {
		legacyOK, err := s.canUseLegacyTree(ctx, viewer, target, q)
		if err != nil {
			return "", nil, err
		}
		filter = ` AND (sp.level IS NOT NULL OR (? AND ` + missingSnapshot + `))`
		args = append(args, legacyOK)
	}
	branchScope, branchArgs := q.reportBranchScope()
	return filter + branchScope, append(args, branchArgs...), nil
}

func sumAggs(m map[reportBranch]aggRow) aggRow {
	var sum aggRow
	for _, r := range m {
		sum = addAgg(sum, r)
	}
	return sum
}

func addAgg(a, b aggRow) aggRow {
	return aggRow{
		BetCount:          a.BetCount + b.BetCount,
		MissingSnapshots:  a.MissingSnapshots + b.MissingSnapshots,
		BetMoney:          a.BetMoney.Add(b.BetMoney),
		MemberResult:      a.MemberResult.Add(b.MemberResult),
		MemberWater:       a.MemberWater.Add(b.MemberWater),
		ParentHoldTO:      a.ParentHoldTO.Add(b.ParentHoldTO),
		ParentProfitTO:    a.ParentProfitTO.Add(b.ParentProfitTO),
		ParentProfit:      a.ParentProfit.Add(b.ParentProfit),
		ParentTotalProfit: a.ParentTotalProfit.Add(b.ParentTotalProfit),
		ParentCommission:  a.ParentCommission.Add(b.ParentCommission),
		ParentOddsDiff:    a.ParentOddsDiff.Add(b.ParentOddsDiff),
		ParentHoldMoney:   a.ParentHoldMoney.Add(b.ParentHoldMoney),
		ChildHoldTO:       a.ChildHoldTO.Add(b.ChildHoldTO),
		ChildProfitTO:     a.ChildProfitTO.Add(b.ChildProfitTO),
	}
}

func boolInt(b bool) int {
	if b {
		return 1
	}
	return 0
}

func maxInt(v, def int) int {
	if v <= 0 {
		return def
	}
	return v
}

func pageSizeOf(q Query) int {
	if q.PageSize <= 0 {
		return DefaultPageSize
	}
	return min(q.PageSize, MaxPageSize)
}

func reportPage[T any](rows []T, q Query) (page []T, index, size, count int) {
	index, size = maxInt(q.PageIndex, 1), pageSizeOf(q)
	count = (len(rows) + size - 1) / size
	if index > count {
		return rows[:0], index, size, count
	}
	start := (index - 1) * size
	return rows[start:min(start+size, len(rows))], index, size, count
}

func oneNum() Num { return num(decimal.NewFromInt(1)) }

// BetDetailData /Report/GetReportBetDetail 响应。
type BetDetailData struct {
	PageIndex       int            `json:"PageIndex"`
	PageCount       int            `json:"PageCount"`
	PageSize        int            `json:"PageSize"`
	RecordCount     int            `json:"RecordCount"`
	LevelLow        int            `json:"LevelLow"`
	LevelHigh       int            `json:"LevelHigh"`
	DataList        []BetDetailRow `json:"DataList"`
	PathInfo        PathInfo       `json:"PathInfo"`
	WaterMode       int            `json:"WaterMode"`
	IsEnablePackage int            `json:"IsEnablePackage"`
	GameList        []GameListItem `json:"GameList"`
	CurrentGameId   int            `json:"CurrentGameId"`
}

type GameListItem struct {
	GameId       int    `json:"GameId"`
	GameName     string `json:"GameName"`
	BalanceGroup int    `json:"BalanceGroup"`
}

type ParentNode struct {
	Id        int64   `json:"Id"`
	Level     int     `json:"Level"`
	WaterRate *string `json:"WaterRate"`
	HoldRate  *string `json:"HoldRate"`
	HoldMoney Num     `json:"HoldMoney"`
	Odds      Num     `json:"Odds"`
}

type BetDetailRow struct {
	GameId          int     `json:"GameId"`
	GameName        string  `json:"GameName"`
	MemberId        int64   `json:"MemberId"`
	MemberLevel     int     `json:"MemberLevel"`
	BetId           int64   `json:"BetId"`
	BetNo           int     `json:"BetNo"`
	SerialNo        int64   `json:"SerialNo"`
	BetTime         string  `json:"BetTime"`
	BetWay          int     `json:"BetWay"`
	PeriodNo        string  `json:"PeriodNo"`
	IsBetNoShow     int     `json:"IsBetNoShow"`
	IsPrint         int     `json:"IsPrint"`
	PrintTime       *string `json:"PrintTime"`
	BetNoName       string  `json:"BetNoName"`
	IsSerial        int     `json:"IsSerial"`
	Odds            Num     `json:"Odds"`
	Odds2           Num     `json:"Odds2"`
	OddsExtend2     Num     `json:"OddsExtend2"`
	OddsExtend3     Num     `json:"OddsExtend3"`
	FinalOdds       Num     `json:"FinalOdds"`
	OddsStr         *string `json:"OddsStr"`
	Odds2Str        *string `json:"Odds2Str"`
	HandicapId      string  `json:"HandicapId"`
	BetMoney        Num     `json:"BetMoney"`
	MemberWaterRate Num     `json:"MemberWaterRate"`

	MemberResultMoney         Num `json:"MemberResultMoney"`
	MemberWaterMoney          Num `json:"MemberWaterMoney"`
	MemberProfitMoney         Num `json:"MemberProfitMoney"`
	MemberDiffOddsAward       Num `json:"MemberDiffOddsAward"`
	MemberResultMoneyPossible Num `json:"MemberResultMoneyPossible"`

	YourResultResultMoney Num `json:"YourResultResultMoney"`
	YourResultProfitMoney Num `json:"YourResultProfitMoney"`
	YourResultWaterMoney  Num `json:"YourResultWaterMoney"`

	MissingShareSnapshotCount int64 `json:"MissingShareSnapshotCount,omitempty"`

	Parents []ParentNode `json:"Parents"`

	ResultStatus   string  `json:"ResultStatus"`
	SettleStatus   int     `json:"SettleStatus"`
	IsCancel       int     `json:"IsCancel"`
	CanCancel      bool    `json:"CanCancel"`
	OddsStatus     int     `json:"OddsStatus"`
	PackageCount   int     `json:"PackageCount"`
	MarketTypeId   int     `json:"MarketTypeId"`
	MarketTypeName string  `json:"MarketTypeName"`
	BetStatus      *string `json:"BetStatus"`
	EventName      string  `json:"EventName"`
}

// BetDetail GET /Report/GetReportBetDetail：逐注明细（含各级占成 Parents 与查看者自身结果）。
func (s *Service) BetDetail(ctx context.Context, viewer Account, q Query) (*BetDetailData, error) {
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
	sql := `SELECT b.id, b.member_id, b.game_id, b.period_no, b.bet_no, b.bet_no_name, b.serial_no,
	               b.odds, b.total_money, b.water_rate, b.handicap_id, b.result_status, b.settle_status,
	               b.water_money, b.profit_money, b.market_type_id,
	               to_char(b.created_at AT TIME ZONE 'Asia/Shanghai', 'YYYY-MM-DD HH24:MI:SS') AS bet_time,
	               COALESCE(g.name, '') AS game_name, COALESCE(a.member_level, 0) AS member_level,
	               CASE WHEN wb.bet_id IS NOT NULL THEN 2 ELSE 1 END AS bet_way,
	               sp.level AS viewer_share_level, rs.result_money AS viewer_result, rs.water_money AS viewer_water
	        FROM bets b
	        LEFT JOIN game_settings g ON g.game_id = b.game_id
	        LEFT JOIN accounts a ON a.member_id = b.member_id
	        LEFT JOIN waybet_bets wb ON wb.bet_id = b.id ` + joinReportOwner + `
	        LEFT JOIN bet_share_results rs ON rs.bet_id = b.id AND rs.level = sp.level
	        WHERE `
	var args []any
	if q.ReportType == 1 && q.ChildType == ChildTypeLedgerItem && target.Level < LevelMember &&
		len(q.GameIDs) == 1 && q.GameIDs[0] > 0 && q.MarketCategoryID > 0 && q.BetNo > 0 {
		// The ledger owner can differ from the viewer whose results we display.
		eligible, ledgerArgs, err := s.ledgerSQL(ctx, viewer, target, q, from, to, "b.id")
		if err != nil {
			return nil, err
		}
		sql += "b.id IN (" + eligible + " AND b.bet_no = ?)"
		args = append([]any{viewer.MemberID}, ledgerArgs...)
		args = append(args, q.BetNo)
	} else {
		filter, scopeArgs, err := s.memberReportScope(ctx, viewer, target, q)
		if err != nil {
			return nil, err
		}
		sql += `b.member_id = ? AND b.created_at >= ? AND b.created_at < ?` + filter
		args = append([]any{viewer.MemberID, target.MemberID, from, to}, scopeArgs...)
		settleSQL, settleArg := settleStatusSQL(q.SettleStatus)
		sql += settleSQL
		args = append(args, settleArg)
		if len(q.GameIDs) > 0 {
			sql += " AND b.game_id IN ?"
			args = append(args, q.GameIDs)
		}
		if q.PeriodNo != 0 {
			sql += " AND b.period_no = ?"
			args = append(args, strconv.FormatInt(q.PeriodNo, 10))
		}
	}
	if q.DetailGameID != nil && *q.DetailGameID > 0 {
		sql += " AND b.game_id = ?"
		args = append(args, *q.DetailGameID)
	}
	sql += " ORDER BY b.created_at DESC, b.id DESC"
	var raw []struct {
		ID               int64            `gorm:"column:id"`
		MemberID         int64            `gorm:"column:member_id"`
		GameID           int              `gorm:"column:game_id"`
		PeriodNo         string           `gorm:"column:period_no"`
		BetNo            int              `gorm:"column:bet_no"`
		BetNoName        string           `gorm:"column:bet_no_name"`
		SerialNo         int64            `gorm:"column:serial_no"`
		Odds             decimal.Decimal  `gorm:"column:odds"`
		TotalMoney       decimal.Decimal  `gorm:"column:total_money"`
		WaterRate        decimal.Decimal  `gorm:"column:water_rate"`
		HandicapID       int              `gorm:"column:handicap_id"`
		ResultStatus     string           `gorm:"column:result_status"`
		SettleStatus     int              `gorm:"column:settle_status"`
		WaterMoney       decimal.Decimal  `gorm:"column:water_money"`
		ProfitMoney      decimal.Decimal  `gorm:"column:profit_money"`
		MarketTypeID     int              `gorm:"column:market_type_id"`
		BetTime          string           `gorm:"column:bet_time"`
		GameName         string           `gorm:"column:game_name"`
		MemberLevel      int              `gorm:"column:member_level"`
		BetWay           int              `gorm:"column:bet_way"`
		ViewerShareLevel *int             `gorm:"column:viewer_share_level"`
		ViewerResult     *decimal.Decimal `gorm:"column:viewer_result"`
		ViewerWater      *decimal.Decimal `gorm:"column:viewer_water"`
	}
	if err := s.db.WithContext(ctx).Raw(sql, args...).Scan(&raw).Error; err != nil {
		return nil, err
	}

	ids := make([]int64, 0, len(raw))
	for _, r := range raw {
		ids = append(ids, r.ID)
	}
	sharesByBet := map[int64][]shareRow{}
	if len(ids) > 0 {
		var shares []shareRow
		if err := s.db.WithContext(ctx).Raw(`SELECT bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds
			FROM bet_shares WHERE bet_id IN ? ORDER BY level`, ids).Scan(&shares).Error; err != nil {
			return nil, err
		}
		for _, sh := range shares {
			sharesByBet[sh.BetID] = append(sharesByBet[sh.BetID], sh)
		}
	}

	rows := make([]BetDetailRow, 0, len(raw))
	for _, r := range raw {
		memberWater := r.WaterMoney
		memberProfit := r.ProfitMoney.Add(r.WaterMoney)
		if r.SettleStatus == 0 {
			memberWater = r.TotalMoney.Mul(r.WaterRate).Div(decimal.NewFromInt(100))
			memberProfit = decimal.Zero
		}
		row := BetDetailRow{
			GameId:                    r.GameID,
			GameName:                  r.GameName,
			MemberId:                  r.MemberID,
			MemberLevel:               r.MemberLevel,
			BetId:                     r.ID,
			BetNo:                     r.BetNo,
			SerialNo:                  r.SerialNo,
			BetTime:                   r.BetTime,
			BetWay:                    r.BetWay,
			PeriodNo:                  r.PeriodNo,
			BetNoName:                 r.BetNoName,
			Odds:                      num(r.Odds),
			Odds2:                     num(r.Odds),
			HandicapId:                fmt.Sprint(r.HandicapID),
			BetMoney:                  num(r.TotalMoney),
			MemberWaterRate:           num(r.WaterRate.Div(decimal.NewFromInt(100))),
			MemberResultMoney:         num(r.ProfitMoney),
			MemberWaterMoney:          num(memberWater),
			MemberProfitMoney:         num(memberProfit),
			MemberResultMoneyPossible: num(r.TotalMoney.Mul(r.Odds.Sub(decimal.NewFromInt(1)))),
			ResultStatus:              r.ResultStatus,
			SettleStatus:              r.SettleStatus,
			MarketTypeId:              r.MarketTypeID,
			Parents:                   buildParents(sharesByBet[r.ID]),
		}
		if len(sharesByBet[r.ID]) == 0 {
			row.MissingShareSnapshotCount = 1
		}
		if r.ViewerResult != nil {
			row.YourResultResultMoney = num(*r.ViewerResult)
			row.YourResultWaterMoney = num(*r.ViewerWater)
			row.YourResultProfitMoney = num(decimal.Zero) // 真实站该列恒为 0（补货口径）
		} else if r.SettleStatus == 0 && r.ViewerShareLevel != nil {
			shares := make([]betpkg.BetShare, 0, len(sharesByBet[r.ID]))
			for _, share := range sharesByBet[r.ID] {
				shares = append(shares, betpkg.BetShare{
					Level: share.Level, MemberID: share.MemberID, HoldRate: share.HoldRate,
					UpperHoldSum: share.UpperSum, WaterRate: share.Water, Odds: share.Odds,
				})
			}
			for _, projected := range betpkg.ComputeShareResults(uint64(r.ID), shares, r.TotalMoney, decimal.Zero, r.WaterRate, false) {
				if projected.Level == *r.ViewerShareLevel {
					row.YourResultWaterMoney = num(projected.WaterMoney)
					break
				}
			}
		}
		rows = append(rows, row)
	}

	games := []GameListItem{{GameId: 0, GameName: "全部"}}
	for _, game := range s.gameList(ctx) {
		if len(q.GameIDs) == 0 || slices.Contains(q.GameIDs, game.GameId) {
			games = append(games, game)
		}
	}
	currentGame := 0
	if q.DetailGameID != nil {
		currentGame = *q.DetailGameID
	} else if len(games) == 2 {
		currentGame = games[1].GameId
	}
	page, pageIndex, pageSize, pageCount := reportPage(rows, q)
	if len(page) > 0 {
		subtotal := betDetailTotal(page)
		subtotal.MemberResultMoneyPossible = betDetailPossibleTotal(page)
		total := betDetailTotal(rows)
		page = append(slices.Clip(page), subtotal, total)
	}
	path, err := s.reportPath(ctx, viewer, target, q, true,
		"SELECT b.id, b.member_id, 11 AS level FROM bets b WHERE b.id IN ?", []any{ids})
	if err != nil {
		return nil, err
	}
	path.ReportName = "报表 注单报表"
	return &BetDetailData{
		PageIndex:     pageIndex,
		PageCount:     pageCount,
		PageSize:      pageSize,
		RecordCount:   len(rows),
		LevelLow:      10,
		LevelHigh:     2,
		DataList:      page,
		PathInfo:      path,
		GameList:      games,
		CurrentGameId: currentGame,
	}, nil
}

func betDetailPossibleTotal(rows []BetDetailRow) Num {
	total := Num{}
	for _, row := range rows {
		total = total.add(row.MemberResultMoneyPossible)
	}
	return total
}

func betDetailTotal(rows []BetDetailRow) BetDetailRow {
	total := BetDetailRow{Parents: make([]ParentNode, len(rows[0].Parents)), SettleStatus: rows[0].SettleStatus}
	for _, row := range rows {
		total.MissingShareSnapshotCount += row.MissingShareSnapshotCount
		total.BetMoney = total.BetMoney.add(row.BetMoney)
		total.MemberResultMoney = total.MemberResultMoney.add(row.MemberResultMoney)
		total.MemberWaterMoney = total.MemberWaterMoney.add(row.MemberWaterMoney)
		total.MemberProfitMoney = total.MemberProfitMoney.add(row.MemberProfitMoney)
		total.MemberDiffOddsAward = total.MemberDiffOddsAward.add(row.MemberDiffOddsAward)
		total.YourResultResultMoney = total.YourResultResultMoney.add(row.YourResultResultMoney)
		total.YourResultProfitMoney = total.YourResultProfitMoney.add(row.YourResultProfitMoney)
		total.YourResultWaterMoney = total.YourResultWaterMoney.add(row.YourResultWaterMoney)
	}
	return total
}

type shareRow struct {
	BetID    int64           `gorm:"column:bet_id"`
	Level    int             `gorm:"column:level"`
	MemberID int64           `gorm:"column:member_id"`
	HoldRate decimal.Decimal `gorm:"column:hold_rate"`
	UpperSum decimal.Decimal `gorm:"column:upper_hold_sum"`
	Water    decimal.Decimal `gorm:"column:water_rate"`
	Odds     decimal.Decimal `gorm:"column:odds"`
}

// buildParents 生成注单明细的各级占成（真实站按 10→2 倒序，缺失级为 0）。
func buildParents(shares []shareRow) []ParentNode {
	byLevel := make(map[int]shareRow, len(shares))
	for _, sh := range shares {
		byLevel[sh.Level] = sh
	}
	out := make([]ParentNode, 0, 9)
	for lv := 10; lv >= 2; lv-- {
		sh, ok := byLevel[lv]
		if !ok || sh.MemberID == 0 {
			out = append(out, ParentNode{Level: lv})
			continue
		}
		water := strings.TrimRight(strings.TrimRight(sh.Water.StringFixed(4), "0"), ".") + "%"
		hold := strings.TrimRight(strings.TrimRight(sh.HoldRate.StringFixed(4), "0"), ".") + "%"
		out = append(out, ParentNode{
			Id:        sh.MemberID,
			Level:     lv,
			WaterRate: &water,
			HoldRate:  &hold,
			Odds:      num(sh.Odds),
		})
	}
	return out
}

func (s *Service) gameList(ctx context.Context) []GameListItem {
	var rows []struct {
		GameID int    `gorm:"column:game_id"`
		Name   string `gorm:"column:name"`
	}
	_ = s.db.WithContext(ctx).Raw(`SELECT game_id, name FROM game_settings ORDER BY game_id`).Scan(&rows).Error
	out := make([]GameListItem, 0, len(rows))
	for _, r := range rows {
		out = append(out, GameListItem{GameId: r.GameID, GameName: r.Name, BalanceGroup: 1})
	}
	return out
}

// InitData /Report/GetReportLimitDays、/ProfitReport/GetInit 的响应。
// 结构取自真实抓包 capture-evidence/agent-reports-visual-20261210。
type InitData struct {
	LimitDays                        int            `json:"LimitDays"`
	Games                            []GameListItem `json:"Games"`
	Last3Months                      []string       `json:"Last3Months"`
	IsTradingBackendFieldsVisible    bool           `json:"IsTradingBackendFieldsVisible"`
	IsEnabledOddsRecudeFieldsVisible bool           `json:"IsEnabledOddsRecudeFieldsVisible"`
	IsAllowHoldMoneyDiscountReport   bool           `json:"IsAllowHoldMoneyDiscountReport"`
	IsTradingBackendCompany          bool           `json:"IsTradingBackendCompany"`
	EnabledProfitReportStatus        int            `json:"EnabledProfitReportStatus"`
}

// LimitDays 报表页初始化数据（查询天数上限、可选游戏、最近三个月）。
func (s *Service) LimitDays(ctx context.Context, viewer Account) (*InitData, error) {
	days, err := s.reportDays(ctx, viewer.Level)
	if err != nil {
		return nil, err
	}
	now := time.Now().In(reportLocation)
	months := make([]string, 0, 3)
	for i := 3; i >= 1; i-- {
		months = append(months, now.AddDate(0, -i, 0).Format("2006/01"))
	}
	return &InitData{
		LimitDays:   days,
		Games:       s.gameList(ctx),
		Last3Months: months,
	}, nil
}

// CompanyGames GET /Report/GetCompanyGames：Data 直接是游戏数组。
func (s *Service) CompanyGames(ctx context.Context) []GameListItem {
	return s.gameList(ctx)
}

// Periods GET /Report/GetPeriodData：报表页期号下拉。参数 Data=JSON{startDate,endDate,gameId}。
// 返回 {Periods:[...]}（前端模板 tpl_period 兼容该结构）。
func (s *Service) Periods(ctx context.Context, rawData string, gameID int) (map[string]any, error) {
	start, end := "", ""
	if rawData != "" {
		var p struct {
			StartDate string `json:"startDate"`
			EndDate   string `json:"endDate"`
			GameId    int    `json:"gameId"`
		}
		if err := json.Unmarshal([]byte(rawData), &p); err == nil {
			start, end = p.StartDate, p.EndDate
			if gameID == 0 {
				gameID = p.GameId
			}
		}
	}
	from, to, err := parseRange(start, end)
	if err != nil {
		return nil, err
	}
	sql := `SELECT period_no FROM draws WHERE draw_time >= ? AND draw_time < ?`
	args := []any{from, to}
	if gameID != 0 {
		sql += " AND game_id = ?"
		args = append(args, gameID)
	}
	sql += " ORDER BY period_no DESC LIMIT 500"
	var periods []string
	if err := s.db.WithContext(ctx).Raw(sql, args...).Scan(&periods).Error; err != nil {
		return nil, err
	}
	return map[string]any{"Periods": periods}, nil
}
