package monitor

import (
	"crypto/subtle"
	"encoding/json"
	"net/http"
	"strconv"
	"strings"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

type TokenParser interface {
	ParseToken(token string) (int64, bool)
}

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
	r.GET("/Monitor/GetRealBetList", h.RealBetList)
	r.GET("/Monitor/GetBetList", h.BetList)
	r.GET("/Monitor/GetPageInit", h.PageInit)
	r.GET("/Monitor/GetPageRefresh", h.PageRefresh)
	r.GET("/Monitor/GetQuickOdds", h.QuickOdds)
	r.GET("/api/internal/monitor/open-bets", h.InternalOpenBets)
}

func (h *Handler) viewer(c *gin.Context) (Account, bool, bool) {
	if h.adminKey != "" &&
		subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) == 1 {
		acc := Account{}
		if raw := strings.TrimSpace(c.Query("viewer")); raw != "" {
			if id, err := strconv.ParseInt(raw, 10, 64); err == nil && id > 0 {
				if a, err := h.svc.Account(c.Request.Context(), id); err == nil {
					acc = a
				}
			}
		}
		return acc, true, true
	}
	header := c.GetHeader("Authorization")
	if strings.HasPrefix(header, "Bearer ") {
		if id, ok := h.auth.ParseToken(strings.TrimPrefix(header, "Bearer ")); ok {
			if acc, err := h.svc.Account(c.Request.Context(), id); err == nil {
				return acc, false, true
			}
		}
	}
	if cookie, err := c.Cookie("daxin_go_session"); err == nil {
		var id int64
		var name string
		var valid bool
		if parser, ok := h.auth.(interface {
			ParseBridgeFor(string, string, ...string) (int64, string, bool)
		}); ok {
			id, name, valid = parser.ParseBridgeFor(cookie, h.bridgeSecret, "admin", "agent")
		} else if parser, ok := h.auth.(interface {
			ParseBridgeSessionValue(string, string) (int64, string, bool)
		}); ok {
			id, name, valid = parser.ParseBridgeSessionValue(cookie, h.bridgeSecret)
		}
		if valid {
			if id == 0 {
				return Account{Level: 0}, true, true
			}
			if acc, err := h.svc.Account(c.Request.Context(), id); err == nil {
				return acc, false, true
			} else if name != "" {
				if byName, err2 := h.svc.AccountByName(c.Request.Context(), name); err2 == nil {
					return byName, false, true
				}
			}
		}
	}
	return Account{}, false, false
}

func (h *Handler) RealBetList(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	h.writeBetList(c, viewer, admin, false)
}

func (h *Handler) BetList(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	h.writeBetList(c, viewer, admin, true)
}

func (h *Handler) writeBetList(c *gin.Context, viewer Account, admin bool, detail bool) {
	q := parseQuery(c)
	q.Admin = admin
	if !detail {
		q.OpenOnly = true
	}
	data, err := h.svc.List(c.Request.Context(), viewer, q)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	if detail {
		c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data.Real()})
}

func (h *Handler) PageInit(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	data, err := h.svc.PageInit(c.Request.Context(), viewer, admin, gameIDOf(c), marketTypeIDsOf(c))
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) PageRefresh(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	handicap := atoiOr(firstNonEmpty(c.Query("handicapId"), c.Query("handicap_id")), 0)
	data, err := h.svc.PageRefresh(c.Request.Context(), viewer, admin, gameIDOf(c), marketTypeIDsOf(c), handicap)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

// InternalOpenBets 供本地 sim 监控页取账房真值（管理令牌鉴权，不是浏览器入口）。
func (h *Handler) InternalOpenBets(c *gin.Context) {
	if h.adminKey == "" ||
		subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return
	}
	gameID := atoiOr(c.Query("game_id"), 0)
	periodNo := strings.TrimSpace(c.Query("period_no"))
	if gameID == 0 || periodNo == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少 game_id 或 period_no"})
		return
	}
	viewer := Account{}
	admin := true
	if raw := strings.TrimSpace(c.Query("viewer_id")); raw != "" {
		id, err := strconv.ParseInt(raw, 10, 64)
		if err != nil || id <= 0 {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "viewer_id 参数错误"})
			return
		}
		acc, err := h.svc.Account(c.Request.Context(), id)
		if err != nil || acc.MemberID == 0 {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "查看者不存在"})
			return
		}
		viewer = acc
		admin = false
	}
	rows, err := h.svc.OpenBets(c.Request.Context(), gameID, periodNo, viewer, admin)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "查询失败"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": rows})
}

func (h *Handler) QuickOdds(c *gin.Context) {
	viewer, admin, ok := h.viewer(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未登录或会话已失效"})
		return
	}
	data, err := h.svc.QuickOdds(c.Request.Context(), viewer, admin, gameIDOf(c))
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

// gameIDOf 游戏 id：query gameId/GameId、cookie daxin_game_id、header X-Game-Id。
func gameIDOf(c *gin.Context) int {
	if v := atoiOr(firstNonEmpty(c.Query("gameId"), c.Query("GameId")), 0); v > 0 {
		return v
	}
	if v, err := c.Cookie("daxin_game_id"); err == nil {
		if id, err := strconv.Atoi(v); err == nil && id > 0 {
			return id
		}
	}
	if id, err := strconv.Atoi(c.GetHeader("X-Game-Id")); err == nil && id > 0 {
		return id
	}
	return 0
}

// marketTypeIDsOf 解析 MarketTypeIds（真实站传 JSON 数组，如 ["13001","13002"]）。
func marketTypeIDsOf(c *gin.Context) []int {
	raw := firstNonEmpty(c.Query("MarketTypeIds"), c.Query("marketTypeIds"))
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil
	}
	if strings.HasPrefix(raw, "[") {
		var nums []json.Number
		if err := json.Unmarshal([]byte(raw), &nums); err == nil {
			out := make([]int, 0, len(nums))
			for _, n := range nums {
				if v, err := strconv.Atoi(n.String()); err == nil && v > 0 {
					out = append(out, v)
				}
			}
			return out
		}
		var strs []string
		if err := json.Unmarshal([]byte(raw), &strs); err == nil {
			out := make([]int, 0, len(strs))
			for _, s := range strs {
				if v, err := strconv.Atoi(s); err == nil && v > 0 {
					out = append(out, v)
				}
			}
			return out
		}
		return nil
	}
	return ParseIDs(raw)
}

func parseQuery(c *gin.Context) Query {
	q := Query{
		PageIndex: atoiOr(firstNonEmpty(c.Query("pageindex"), c.Query("pageIndex")), 1),
		PageSize:  atoiOr(firstNonEmpty(c.Query("pagesize"), c.Query("pageSize")), DefaultPageSize),
		PeriodNo:  firstNonEmpty(c.Query("periodNo"), c.Query("PeriodNo")),
		Account:   firstNonEmpty(c.Query("account"), c.Query("Account")),
		IsRefresh: atoiOr(c.Query("IsRefresh"), 0),
	}
	q.BetNo = atoiOr(c.Query("betNo"), 0)
	q.GameIDs = ParseIDs(firstNonEmpty(c.Query("GameIds"), c.Query("gameIds")))
	if v := c.Query("betMoney"); v != "" {
		if d, err := decimal.NewFromString(v); err == nil {
			q.BetMoney = d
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
