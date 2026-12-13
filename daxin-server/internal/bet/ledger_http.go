package bet

import (
	"crypto/subtle"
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

// businessDate 与真实站口径一致：04:00 前的注单归前一业务日。
func businessDate(t time.Time) string {
	return t.Add(-4 * time.Hour).Format("2006-01-02")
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
			day.ProfitMoney = day.ProfitMoney.Add(row.ProfitMoney)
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

func (h *MemberLedgerHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/internal/member")
	g.GET("/ledger", h.Ledger)
}
