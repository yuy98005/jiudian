package bet

import (
	"crypto/subtle"
	"database/sql"
	"errors"
	"net/http"
	"sort"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// MemberLedgerHandler 提供只读会员账本快照，供过渡期 sim 页面取同一账本。
// 使用管理令牌而不是会员会话：调用方是本地 sim 进程，不是浏览器。
type MemberLedgerHandler struct {
	db       *gorm.DB
	adminKey string
}

func NewMemberLedgerHandler(db *gorm.DB, adminKey string) *MemberLedgerHandler {
	return &MemberLedgerHandler{db: db, adminKey: adminKey}
}

func (h *MemberLedgerHandler) authorized(c *gin.Context) bool {
	if h.adminKey == "" {
		c.JSON(http.StatusServiceUnavailable, gin.H{"Status": 0, "Message": "账本接口未配置管理令牌"})
		return false
	}
	if subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return false
	}
	return true
}

type ledgerDay struct {
	Date        string          `json:"Date"`
	BetCount    int64           `json:"BetCount"`
	BetMoney    decimal.Decimal `json:"BetMoney"`
	WaterMoney  decimal.Decimal `json:"WaterMoney"`
	ProfitMoney decimal.Decimal `json:"ProfitMoney"`
}

type ledgerSnapshot struct {
	Account   string          `json:"Account"`
	MemberID  int64           `json:"MemberId"`
	Balance   decimal.Decimal `json:"Balance"`
	Credit    decimal.Decimal `json:"Credit"`
	MoneyType int16           `json:"MoneyType"`
	Days      []ledgerDay     `json:"Days"`
}

var platformLocation = func() *time.Location {
	loc, err := time.LoadLocation("Asia/Shanghai")
	if err != nil {
		return time.FixedZone("Asia/Shanghai", 8*60*60)
	}
	return loc
}()

// businessDate 与真实站口径一致：04:00 前的注单归前一业务日。
func businessDate(t time.Time) string {
	return businessDayStart(t).Format("2006-01-02")
}

func businessDayStart(t time.Time) time.Time {
	y, m, d := t.In(platformLocation).Add(-4 * time.Hour).Date()
	return time.Date(y, m, d, 4, 0, 0, 0, platformLocation)
}

// Ledger GET /api/internal/member/ledger?account=NAME[&days=21]
func (h *MemberLedgerHandler) Ledger(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	name := c.Query("account")
	if name == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号"})
		return
	}
	var account accountMoneyRow
	if err := h.db.Where("account = ? OR custom_account = ?", name, name).First(&account).Error; err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
		return
	}
	days, err := strconv.Atoi(c.DefaultQuery("days", "21"))
	if err != nil || days < 1 || days > 60 {
		days = 21
	}
	since := time.Now().AddDate(0, 0, -days)
	var rows []Bet
	if err := h.db.Where("member_id = ? AND created_at >= ?", account.MemberID, since).
		Order("created_at").Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "账本查询错误"})
		return
	}
	byDate := make(map[string]*ledgerDay, days)
	for _, row := range rows {
		date := businessDate(row.CreatedAt)
		day := byDate[date]
		if day == nil {
			day = &ledgerDay{Date: date}
			byDate[date] = day
		}
		day.BetCount++
		day.BetMoney = day.BetMoney.Add(row.TotalMoney)
		day.WaterMoney = day.WaterMoney.Add(row.WaterMoney)
		if row.SettleStatus == 1 {
			day.ProfitMoney = day.ProfitMoney.Add(row.NetProfitMoney)
		}
	}
	out := make([]ledgerDay, 0, len(byDate))
	for _, day := range byDate {
		out = append(out, *day)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Date < out[j].Date })
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": ledgerSnapshot{
		Account: account.Account, MemberID: account.MemberID,
		Balance: account.Balance, Credit: account.Credit, MoneyType: account.MoneyType, Days: out,
	}})
}

func (h *MemberLedgerHandler) accountAndBets(c *gin.Context, date string, gameID, settleStatus int) (*accountMoneyRow, []Bet, bool) {
	name := c.Query("account")
	if name == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号"})
		return nil, nil, false
	}
	var account accountMoneyRow
	if err := h.db.Where("account = ? OR custom_account = ?", name, name).First(&account).Error; err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
		return nil, nil, false
	}
	day, err := time.ParseInLocation("2006-01-02", date, platformLocation)
	if err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(C1)"})
		return nil, nil, false
	}
	start := day.Add(4 * time.Hour)
	end := start.AddDate(0, 0, 1)
	query := h.db.Where("member_id = ? AND created_at >= ? AND created_at < ?", account.MemberID, start, end)
	if gameID != 0 {
		query = query.Where("game_id = ?", gameID)
	}
	if settleStatus >= 0 {
		query = query.Where("settle_status = ?", settleStatus)
	}
	var rows []Bet
	if err := query.Order("created_at, id").Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "账本查询错误"})
		return nil, nil, false
	}
	return &account, rows, true
}

func atoiDefault(raw string, def int) int {
	value, err := strconv.Atoi(raw)
	if err != nil {
		return def
	}
	return value
}

type dateSummaryRow struct {
	SettleStatus int             `json:"SettleStatus"`
	GameID       int             `json:"GameId"`
	BetCount     int64           `json:"BetCount"`
	BetMoney     decimal.Decimal `json:"BetMoney"`
	ResultMoney  decimal.Decimal `json:"ResultMoney"`
	WaterMoney   decimal.Decimal `json:"WaterMoney"`
	ProfitMoney  decimal.Decimal `json:"ProfitMoney"`
}

// DateSummary GET /api/internal/member/ledger/date?account=&date=[&game_id=]
func (h *MemberLedgerHandler) DateSummary(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	date := c.Query("date")
	_, rows, ok := h.accountAndBets(c, date, atoiDefault(c.Query("game_id"), 0), -1)
	if !ok {
		return
	}
	type key struct{ status, game int }
	grouped := map[key]*dateSummaryRow{}
	order := make([]key, 0, len(rows))
	for _, row := range rows {
		k := key{int(row.SettleStatus), row.GameID}
		item := grouped[k]
		if item == nil {
			item = &dateSummaryRow{SettleStatus: k.status, GameID: k.game}
			grouped[k] = item
			order = append(order, k)
		}
		item.BetCount++
		item.BetMoney = item.BetMoney.Add(row.TotalMoney)
		item.WaterMoney = item.WaterMoney.Add(row.WaterMoney)
		if row.SettleStatus == 1 {
			item.ResultMoney = item.ResultMoney.Add(row.ProfitMoney)
			item.ProfitMoney = item.ProfitMoney.Add(row.NetProfitMoney)
		}
	}
	out := make([]dateSummaryRow, 0, len(order))
	for _, k := range order {
		out = append(out, *grouped[k])
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": out})
}

func ledgerTimeName(date string) string {
	day, err := time.ParseInLocation("2006-01-02", date, platformLocation)
	if err != nil {
		return date
	}
	names := [...]string{"星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"}
	return date + " " + names[int(day.Weekday())]
}

type periodSummaryRow struct {
	PeriodNo    string          `json:"PeriodNo"`
	BetCount    int64           `json:"BetCount"`
	BetMoney    decimal.Decimal `json:"BetMoney"`
	ProfitMoney decimal.Decimal `json:"ProfitMoney"`
}

// PeriodSummary GET /api/internal/member/ledger/period?account=&date=&game_id=&settle_status=&page_index=&page_size=
func (h *MemberLedgerHandler) PeriodSummary(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	date := c.Query("date")
	gameID := atoiDefault(c.Query("game_id"), 0)
	settleStatus := atoiDefault(c.Query("settle_status"), 1)
	_, rows, ok := h.accountAndBets(c, date, gameID, settleStatus)
	if !ok {
		return
	}
	grouped := map[string]*periodSummaryRow{}
	order := make([]string, 0, len(rows))
	for _, row := range rows {
		item := grouped[row.PeriodNo]
		if item == nil {
			item = &periodSummaryRow{PeriodNo: row.PeriodNo}
			grouped[row.PeriodNo] = item
			order = append(order, row.PeriodNo)
		}
		item.BetCount++
		item.BetMoney = item.BetMoney.Add(row.TotalMoney)
		if row.SettleStatus == 1 {
			item.ProfitMoney = item.ProfitMoney.Add(row.NetProfitMoney)
		}
	}
	sort.Slice(order, func(i, j int) bool { return order[i] > order[j] })
	pageIndex := atoiDefault(c.DefaultQuery("page_index", "1"), 1)
	pageSize := atoiDefault(c.DefaultQuery("page_size", "30"), 30)
	if pageIndex < 1 {
		pageIndex = 1
	}
	if pageSize < 1 {
		pageSize = 30
	}
	start := (pageIndex - 1) * pageSize
	if start > len(order) {
		start = len(order)
	}
	end := start + pageSize
	if end > len(order) {
		end = len(order)
	}
	page := make([]periodSummaryRow, 0, end-start)
	subtotal, subProfit := decimal.Zero, decimal.Zero
	for _, period := range order[start:end] {
		item := *grouped[period]
		page = append(page, item)
		subtotal = subtotal.Add(item.BetMoney)
		subProfit = subProfit.Add(item.ProfitMoney)
	}
	total, totalProfit := decimal.Zero, decimal.Zero
	for _, item := range grouped {
		total = total.Add(item.BetMoney)
		totalProfit = totalProfit.Add(item.ProfitMoney)
	}
	pageCount := (len(order) + pageSize - 1) / pageSize
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"TimeName": ledgerTimeName(date), "Data": page, "RecordCount": len(order),
		"PageIndex": pageIndex, "PageSize": pageSize, "PageCount": pageCount,
		"SubTotalBetMoney": subtotal, "SubTotalMemberProfitMoney": subProfit,
		"TotalBetMoney": total, "TotalMemberProfitMoney": totalProfit,
	}})
}

// openBetRow 会员“下注状况”桥接行：字段命名对齐 sim/真实站 schema，sim 侧做最终装饰。
type openBetRow struct {
	BetID                 uint64          `json:"BetId"`
	GameID                int             `json:"GameId"`
	PeriodNo              string          `json:"PeriodNo"`
	BetTime               string          `json:"BetTime"`
	BetNo                 int             `json:"BetNo"`
	BetNoName             string          `json:"BetNoName"`
	MarketTypeID          int             `json:"MarketTypeId"`
	Odds                  decimal.Decimal `json:"Odds"`
	BetMoney              decimal.Decimal `json:"BetMoney"`
	TotalMoney            decimal.Decimal `json:"TotalMoney"`
	UnitCount             int             `json:"UnitCount"`
	MemberReturnWaterRate decimal.Decimal `json:"MemberReturnWaterRate"`
	HandicapID            int             `json:"HandicapId"`
	SerialNo              int64           `json:"SerialNo"`
	IsSerial              int             `json:"IsSerial"`
	SettleStatus          int             `json:"SettleStatus"`
	BetStatus             int             `json:"BetStatus"`
	ResultStatus          string          `json:"ResultStatus"`
}

type ledgerBetRow struct {
	BetNo             int             `json:"BetNo"`
	IsSerial          int             `json:"IsSerial"`
	MarketTypeName    string          `json:"MarketTypeName,omitempty"`
	GameID            int             `json:"GameId"`
	BetID             uint64          `json:"BetId"`
	BetTime           string          `json:"BetTime"`
	PeriodNo          string          `json:"PeriodNo"`
	BetNoName         string          `json:"BetNoName"`
	Odds              decimal.Decimal `json:"Odds"`
	HandicapID        int             `json:"HandicapId"`
	BetMoney          decimal.Decimal `json:"BetMoney"`
	MemberWaterRate   decimal.Decimal `json:"MemberWaterRate"`
	ResultStatus      string          `json:"ResultStatus"`
	MemberProfit      decimal.Decimal `json:"MemberProfitMoney"`
	MemberWaterMoney  decimal.Decimal `json:"MemberWaterMoney"`
	MemberPossible    decimal.Decimal `json:"MemberResultMoneyPossible"`
	SettleStatus      int             `json:"SettleStatus"`
	IsCancel          bool            `json:"IsCancel"`
	SerialNo          int64           `json:"SerialNo"`
	PackageCount      int             `json:"PackageCount"`
	OddsStatus        int             `json:"OddsStatus"`
	PrintTime         string          `json:"PrintTime"`
	OddsStr           any             `json:"OddsStr"`
	MemberResultMoney decimal.Decimal `json:"MemberResultMoney"`
}

func ledgerRow(row Bet) ledgerBetRow {
	name, serial := serialListFields(row)
	return ledgerBetRow{
		GameID: row.GameID, BetID: row.ID, BetTime: row.CreatedAt.In(platformLocation).Format("2006-01-02 15:04:05"),
		PeriodNo: row.PeriodNo, BetNo: row.BetNo, IsSerial: serial,
		MarketTypeName: serialName(row.GameID, row.BetNo), BetNoName: name, Odds: row.Odds, HandicapID: row.HandicapID,
		BetMoney: row.TotalMoney, MemberWaterRate: row.WaterRate.Div(decimal.NewFromInt(100)), ResultStatus: row.ResultStatus,
		MemberProfit: row.NetProfitMoney, MemberWaterMoney: row.WaterMoney,
		SettleStatus: int(row.SettleStatus), SerialNo: row.SerialNo,
		MemberResultMoney: row.ProfitMoney,
	}
}

func ledgerAggregate(rows []Bet, settleStatus int) ledgerBetRow {
	out := ledgerBetRow{SettleStatus: settleStatus, ResultStatus: "-"}
	for _, row := range rows {
		out.BetMoney = out.BetMoney.Add(row.TotalMoney)
		if row.SettleStatus == 1 {
			out.MemberProfit = out.MemberProfit.Add(row.NetProfitMoney)
			out.MemberResultMoney = out.MemberResultMoney.Add(row.ProfitMoney)
			out.MemberWaterMoney = out.MemberWaterMoney.Add(row.WaterMoney)
		}
	}
	return out
}

// Detail GET /api/internal/member/ledger/detail?account=&date=[&game_id=&period=&settle_status=&win_lose=&page_index=&page_size=]
func (h *MemberLedgerHandler) Detail(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	date := c.Query("date")
	gameID := atoiDefault(c.Query("game_id"), 0)
	settleStatus := atoiDefault(c.Query("settle_status"), 1)
	period := c.Query("period")
	winLose := c.Query("win_lose")
	_, rows, ok := h.accountAndBets(c, date, gameID, settleStatus)
	if !ok {
		return
	}
	filtered := rows[:0]
	for _, row := range rows {
		if period != "" && row.PeriodNo != period {
			continue
		}
		switch winLose {
		case "1":
			if !row.ProfitMoney.IsPositive() {
				continue
			}
		case "-1":
			if !row.ProfitMoney.IsNegative() {
				continue
			}
		case "0":
			if !row.ProfitMoney.IsZero() {
				continue
			}
		}
		filtered = append(filtered, row)
	}
	pageIndex := atoiDefault(c.DefaultQuery("page_index", "1"), 1)
	pageSize := atoiDefault(c.DefaultQuery("page_size", "30"), 30)
	if pageIndex < 1 {
		pageIndex = 1
	}
	if pageSize < 1 {
		pageSize = 30
	}
	start := (pageIndex - 1) * pageSize
	if start > len(filtered) {
		start = len(filtered)
	}
	end := start + pageSize
	if end > len(filtered) {
		end = len(filtered)
	}
	page := filtered[start:end]
	list := make([]ledgerBetRow, 0, len(page)+2)
	for _, row := range page {
		list = append(list, ledgerRow(row))
	}
	if len(page) > 0 {
		list = append(list, ledgerAggregate(page, settleStatus), ledgerAggregate(filtered, settleStatus))
	}
	pageCount := (len(filtered) + pageSize - 1) / pageSize
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"PageIndex": pageIndex, "PageCount": pageCount, "PageSize": pageSize,
		"RecordCount": len(filtered), "LevelLow": 0, "LevelHigh": 0, "DataList": list,
		"PathInfo": nil, "WaterMode": 0, "IsEnablePackage": 0, "GameList": nil, "CurrentGameId": gameID,
	}})
}

// Open GET /api/internal/member/ledger/open?account=[&game_id=&view=open|failed]
// 下注状况专用：跨全部业务日的未结仓（或失败/撤销）列表，最新在前。
// 与 Detail 不同，不按业务日过滤——未结注单本质上是当前持仓。
func (h *MemberLedgerHandler) Open(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	name := c.Query("account")
	if name == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号"})
		return
	}
	var account accountMoneyRow
	if err := h.db.Where("account = ? OR custom_account = ?", name, name).First(&account).Error; err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
		return
	}
	view := c.DefaultQuery("view", "open")
	query := h.db.Where("member_id = ?", account.MemberID)
	if view == "failed" {
		query = query.Where("bet_status <> 1")
	} else {
		query = query.Where("settle_status = 0 AND bet_status = 1")
	}
	if gameID := atoiDefault(c.Query("game_id"), 0); gameID != 0 {
		query = query.Where("game_id = ?", gameID)
	}
	var rows []Bet
	if err := query.Order("created_at DESC, id DESC").Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "账本查询错误"})
		return
	}
	out := make([]openBetRow, 0, len(rows))
	for _, row := range rows {
		name, isSerial := serialListFields(row)
		out = append(out, openBetRow{
			BetID: row.ID, GameID: row.GameID, PeriodNo: row.PeriodNo,
			BetTime: row.CreatedAt.In(platformLocation).Format("2006-01-02 15:04:05"),
			BetNo:   row.BetNo, BetNoName: name, MarketTypeID: row.MarketTypeID,
			Odds: row.Odds, BetMoney: row.BetMoney, TotalMoney: row.TotalMoney,
			UnitCount: row.UnitCount, MemberReturnWaterRate: row.WaterRate,
			HandicapID: row.HandicapID, SerialNo: row.SerialNo, IsSerial: isSerial,
			SettleStatus: int(row.SettleStatus), BetStatus: int(row.BetStatus),
			ResultStatus: row.ResultStatus,
		})
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"Rows": out, "RecordCount": len(out),
	}})
}

// Heartbeat reads the wallet and both game projections at one PostgreSQL snapshot.
func (h *MemberLedgerHandler) Heartbeat(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	name := c.Query("account")
	gameID := atoiDefault(c.Query("game_id"), 0)
	if name == "" || gameID <= 0 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号或游戏"})
		return
	}
	var account accountMoneyRow
	var open decimal.Decimal
	var recent []Bet
	err := h.db.WithContext(c.Request.Context()).Transaction(func(tx *gorm.DB) error {
		if err := tx.Where("account = ? OR custom_account = ?", name, name).First(&account).Error; err != nil {
			return err
		}
		valid := tx.Model(&Bet{}).Where("member_id = ? AND game_id = ? AND bet_status = 1", account.MemberID, gameID).Session(&gorm.Session{})
		if err := valid.Where("settle_status = 0").Select("COALESCE(SUM(total_money), 0)").Row().Scan(&open); err != nil {
			return err
		}
		return valid.Select("game_id, bet_no, bet_no_name, odds, total_money, created_at").
			Order("created_at DESC, id DESC").Limit(5).Find(&recent).Error
	}, &sql.TxOptions{Isolation: sql.LevelRepeatableRead, ReadOnly: true})
	if errors.Is(err, gorm.ErrRecordNotFound) {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
		return
	}
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "账本查询错误"})
		return
	}
	rows := make([]gin.H, 0, len(recent))
	for _, row := range recent {
		if name := serialName(row.GameID, row.BetNo); name != "" {
			row.BetNoName = name
		}
		rows = append(rows, gin.H{
			"BetNoFullName": row.BetNoName, "Odds": row.Odds, "BetMoney": row.TotalMoney,
			"BetTime": row.CreatedAt.In(platformLocation).Format("2006-01-02 15:04:05"),
		})
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"Credit": account.Credit, "Balance": account.Balance, "BetMoney": open, "BetData": rows,
	}})
}

func (h *MemberLedgerHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/internal/member")
	g.GET("/ledger", h.Ledger)
	g.GET("/ledger/date", h.DateSummary)
	g.GET("/ledger/period", h.PeriodSummary)
	g.GET("/ledger/detail", h.Detail)
	g.GET("/ledger/open", h.Open)
	g.GET("/ledger/heartbeat", h.Heartbeat)
	r.GET("/api/internal/agent/wallets", h.Wallets)
}
