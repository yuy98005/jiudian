package monitor

import (
	"crypto/subtle"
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
		if parser, ok := h.auth.(interface {
			ParseBridgeSessionCookie(string, string) (int64, bool)
		}); ok {
			if id, ok := parser.ParseBridgeSessionCookie(cookie, h.bridgeSecret); ok {
				if acc, err := h.svc.Account(c.Request.Context(), id); err == nil {
					return acc, false, true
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
	q := parseQuery(c)
	q.Admin = admin
	data, err := h.svc.List(c.Request.Context(), viewer, q)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

func (h *Handler) BetList(c *gin.Context) {
	h.RealBetList(c)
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
