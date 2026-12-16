package report

import (
	"crypto/subtle"
	"errors"
	"net/http"
	"strconv"
	"strings"

	"github.com/gin-gonic/gin"
)

// TokenParser 由 auth.Handler 实现（JWT access token / 桥接 cookie）。
type TokenParser interface {
	ParseToken(token string) (int64, bool)
}

// Handler 报表接口。契约对齐真实站：GET /Report/GetReportSummary 等，响应 {"Status":1,"Data":{...}}。
type Handler struct {
	svc          *Service
	auth         TokenParser
	adminKey     string
	bridgeSecret string
}

func NewHandler(svc *Service, auth TokenParser, adminKey, bridgeSecret string) *Handler {
	return &Handler{svc: svc, auth: auth, adminKey: adminKey, bridgeSecret: bridgeSecret}
}

func (h *Handler) RegisterRoutes(r *gin.Engine) {
	// 路径与真实站一致；用完整字面量注册，tools/render_api_plan.py 靠它统计"Go 已有"。
	r.GET("/Report/GetReportSummary", h.Summary)
	r.GET("/Report/GetLedgerSummary", h.Ledger)
	r.GET("/Report/GetReportMemberSummary", h.MemberSummary)
	r.GET("/Report/GetReportBetDetail", h.BetDetail)
	r.GET("/Report/GetReportLimitDays", h.LimitDays)
	r.GET("/Report/GetCompanyGames", h.CompanyGames)
	r.GET("/Report/GetPeriodData", h.Periods)
	r.GET("/ProfitReport/GetInit", h.LimitDays)
}

// viewer 解析查看者：管理令牌 → 公司视角（可用 viewer 参数指定账户）；否则会话令牌。
func (h *Handler) viewer(c *gin.Context) (Account, bool, bool) {
	if h.adminKey != "" &&
		subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) == 1 {
		acc := CompanyViewer()
		if raw := strings.TrimSpace(c.Query("viewer")); raw != "" {
			if id, err := strconv.ParseInt(raw, 10, 64); err == nil && id > 0 {
				if a, err := h.svc.Account(c.Request.Context(), id); err == nil {
					acc = a
				}
			}
		}
		return acc, true, true
	}
	memberID, name, ok := h.session(c)
	if !ok {
		return Account{}, false, false
	}
	if memberID == 0 {
		// 管理端登录映射公司/总控（可看全站）
		return CompanyViewer(), true, true
	}
	acc, err := h.svc.Account(c.Request.Context(), memberID)
	if err != nil && name != "" {
		// sim 账号 id 与本地库 id 可能不同：按账号名兜底
		if byName, err2 := h.svc.AccountByName(c.Request.Context(), name); err2 == nil {
			return byName, false, true
		}
	}
	if err != nil {
		return Account{}, false, false
	}
	return acc, false, true
}

func (h *Handler) session(c *gin.Context) (int64, string, bool) {
	header := c.GetHeader("Authorization")
	if strings.HasPrefix(header, "Bearer ") {
		id, ok := h.auth.ParseToken(strings.TrimPrefix(header, "Bearer "))
		return id, "", ok
	}
	if cookie, err := c.Cookie("daxin_go_session"); err == nil {
		if parser, ok := h.auth.(interface {
			ParseBridgeFor(string, string, ...string) (int64, string, bool)
		}); ok {
			return parser.ParseBridgeFor(cookie, h.bridgeSecret, "admin", "agent")
		}
		if parser, ok := h.auth.(interface {
			ParseBridgeSessionValue(string, string) (int64, string, bool)
		}); ok {
			return parser.ParseBridgeSessionValue(cookie, h.bridgeSecret)
		}
		if parser, ok := h.auth.(interface {
			ParseBridgeSessionCookie(string, string) (int64, bool)
		}); ok {
			id, ok := parser.ParseBridgeSessionCookie(cookie, h.bridgeSecret)
			return id, "", ok
		}
	}
	return 0, "", false
}

func (h *Handler) Summary(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	q := parseQuery(c)
	q.Admin = admin
	data, err := h.svc.Summary(c.Request.Context(), viewer, q)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) Ledger(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	q := parseQuery(c)
	q.Admin = admin
	data, err := h.svc.Ledger(c.Request.Context(), viewer, q)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) MemberSummary(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	q := parseQuery(c)
	q.Admin = admin
	data, err := h.svc.MemberSummary(c.Request.Context(), viewer, q)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) BetDetail(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	q := parseQuery(c)
	q.Admin = admin
	data, err := h.svc.BetDetail(c.Request.Context(), viewer, q)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) LimitDays(c *gin.Context) {
	viewer, _, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	data, err := h.svc.LimitDays(c.Request.Context(), viewer)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) CompanyGames(c *gin.Context) {
	if _, _, ok := h.viewer(c); !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": h.svc.CompanyGames(c.Request.Context())})
}

func (h *Handler) Periods(c *gin.Context) {
	if _, _, ok := h.viewer(c); !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	gameID := atoiOr(firstNonEmpty(c.Query("gameId"), c.Query("gameIds")), 0)
	data, err := h.svc.Periods(c.Request.Context(), c.Query("Data"), gameID)
	if err != nil {
		writeErr(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func writeErr(c *gin.Context, err error) {
	status := http.StatusBadRequest
	if errors.Is(err, ErrForbidden) {
		status = http.StatusForbidden
	}
	c.JSON(status, gin.H{"Status": 0, "Message": err.Error()})
}

func parseQuery(c *gin.Context) Query {
	q := Query{
		StartDate:    firstNonEmpty(c.Query("startDate"), c.Query("start")),
		EndDate:      firstNonEmpty(c.Query("endDate"), c.Query("end")),
		SettleStatus: 1,
		PageIndex:    atoiOr(c.Query("pageindex"), 1),
		PageSize:     atoiOr(c.Query("pagesize"), DefaultPageSize),
	}
	if v, ok := c.GetQuery("settleStatus"); ok && v != "" {
		q.SettleStatus = atoiOr(v, 1)
	}
	if v, ok := c.GetQuery("periodNo"); ok {
		q.PeriodNo, _ = strconv.ParseInt(v, 10, 64)
	}
	q.ReportType = atoiOr(c.Query("reportType"), 0)
	q.ParentID, _ = strconv.ParseInt(firstNonEmpty(c.Query("parentid"), c.Query("parentId")), 10, 64)
	q.BranchID, _ = strconv.ParseInt(c.Query("branchid"), 10, 64)
	q.BranchLevel = atoiOr(c.Query("branchlevel"), 0)
	q.IncludeMissingSnapshot = c.Query("includeMissingSnapshot") == "1"
	q.ChildType = atoiOr(c.Query("childtype"), 0)
	q.ChildLevel = atoiOr(c.Query("childlevel"), 0)
	q.MarketCategoryID = atoiOr(firstNonEmpty(c.Query("marketcategoryid"), c.Query("marketCategoryId")), 0)
	q.BetNo = atoiOr(firstNonEmpty(c.Query("betno"), c.Query("betNo")), 0)
	if id, err := strconv.Atoi(c.Query("gameId")); err == nil && id >= 0 {
		q.DetailGameID = &id
	}
	for _, part := range strings.Split(c.Query("gameIds"), ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if id, err := strconv.Atoi(part); err == nil && id > 0 {
			q.GameIDs = append(q.GameIDs, id)
		}
	}
	return q
}

func firstNonEmpty(values ...string) string {
	for _, v := range values {
		if strings.TrimSpace(v) != "" {
			return strings.TrimSpace(v)
		}
	}
	return ""
}

func atoiOr(raw string, def int) int {
	if raw == "" {
		return def
	}
	if v, err := strconv.Atoi(raw); err == nil {
		return v
	}
	return def
}
