package bet

import (
	"encoding/json"
	"net/http"
	"strconv"
	"strings"
	"sync"

	"github.com/gin-gonic/gin"
)

type TokenParser interface {
	ParseToken(token string) (int64, bool)
}

type Handler struct {
	service      *Service
	auth         TokenParser
	bridgeSecret string
}

func NewHandler(service *Service, auth TokenParser, bridgeSecret ...string) *Handler {
	secret := ""
	if len(bridgeSecret) > 0 {
		secret = bridgeSecret[0]
	}
	return &Handler{service: service, auth: auth, bridgeSecret: secret}
}

func (h *Handler) accountExists(c *gin.Context, memberID int64) bool {
	var acc accountMoneyRow
	err := h.service.db.WithContext(c.Request.Context()).
		Select("member_id").Where("member_id = ?", memberID).First(&acc).Error
	return err == nil && acc.MemberID == memberID
}

func (h *Handler) accountIDByName(c *gin.Context, name string) (int64, bool) {
	var acc accountMoneyRow
	err := h.service.db.WithContext(c.Request.Context()).
		Select("member_id").Where("account = ? OR custom_account = ?", name, name).First(&acc).Error
	if err != nil || acc.MemberID == 0 {
		return 0, false
	}
	return acc.MemberID, true
}

func (h *Handler) memberID(c *gin.Context) (int64, bool) {
	id, _, ok := h.memberIdentity(c)
	return id, ok
}

// Keep the signed name for reads that also bind the account in the ticket query.
func (h *Handler) memberIdentity(c *gin.Context) (int64, string, bool) {
	header := c.GetHeader("Authorization")
	if strings.HasPrefix(header, "Bearer ") {
		id, ok := h.auth.ParseToken(strings.TrimPrefix(header, "Bearer "))
		return id, "", ok
	}
	// 前端零改造桥接：Python 仿真登录成功后签发 HMAC cookie，Go 校验签名而不是裸 member_id。
	// cookie 的 id 是 sim/真实站口径，可能与本地库 member_id 不同；与报表/监控一样按账号名兜底。
	if cookie, err := c.Cookie("daxin_go_session"); err == nil {
		var memberID int64
		var name string
		var valid bool
		if parser, ok := h.auth.(interface {
			ParseBridgeFor(string, string, ...string) (int64, string, bool)
		}); ok {
			memberID, name, valid = parser.ParseBridgeFor(cookie, h.bridgeSecret, "member")
		} else if parser, ok := h.auth.(interface {
			ParseBridgeSessionValue(string, string) (int64, string, bool)
		}); ok {
			memberID, name, valid = parser.ParseBridgeSessionValue(cookie, h.bridgeSecret)
		} else if parser, ok := h.auth.(interface {
			ParseBridgeSessionCookie(string, string) (int64, bool)
		}); ok {
			memberID, valid = parser.ParseBridgeSessionCookie(cookie, h.bridgeSecret)
		}
		if valid {
			if !valid || memberID <= 0 {
				return 0, "", false
			}
			if h.accountExists(c, memberID) {
				return memberID, name, true
			}
			if name != "" {
				if mapped, found := h.accountIDByName(c, name); found {
					return mapped, name, true
				}
			}
			return 0, "", false
		}
	}
	return 0, "", false
}

func firstNonEmpty(values ...string) string {
	for _, value := range values {
		if strings.TrimSpace(value) != "" {
			return strings.TrimSpace(value)
		}
	}
	return ""
}

func parseGameID(c *gin.Context, existing int) int {
	if existing != 0 {
		return existing
	}
	raw := firstNonEmpty(
		c.Query("game_id"), c.Query("gameId"), c.Query("GameId"),
		c.PostForm("game_id"), c.PostForm("gameId"), c.PostForm("GameId"),
		c.GetHeader("X-Game-Id"),
	)
	if cookie, err := c.Cookie("GameId"); err == nil {
		raw = firstNonEmpty(raw, cookie)
	}
	gameID, _ := strconv.Atoi(raw)
	return gameID
}

// parsePlaceRequest 同时支持后端原生 JSON 与原站表单 betParams=JSON。
// 原站请求本身不带 gameId（游戏语境来自游戏域）；本地兼容层接受 query/form/header/cookie 注入。
func parsePlaceRequest(c *gin.Context) (PlaceRequest, error) {
	var req PlaceRequest
	contentType := strings.ToLower(c.GetHeader("Content-Type"))
	if strings.Contains(contentType, "application/json") {
		if err := c.ShouldBindJSON(&req); err != nil {
			return req, err
		}
	} else if encoded := c.PostForm("betParams"); encoded != "" {
		if err := json.Unmarshal([]byte(encoded), &req); err != nil {
			return req, err
		}
	} else if err := c.ShouldBind(&req); err != nil {
		return req, err
	}
	req.GameID = parseGameID(c, req.GameID)
	return req, nil
}

func (h *Handler) DoBet(c *gin.Context) {
	memberID, ok := h.memberID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "token 无效"})
		return
	}
	req, err := parsePlaceRequest(c)
	if err != nil || req.GameID == 0 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "投注参数错误"})
		return
	}
	outcome, err := h.service.placeOnce(c.Request.Context(), memberID, req, c.GetHeader("Idempotency-Key"))
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "下注系统错误"})
		return
	}
	if outcome.Status != 1 {
		c.JSON(http.StatusOK, gin.H{"Status": outcome.Status, "Data": outcome.Message})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": outcome.Data})
}

func (h *Handler) History(c *gin.Context) {
	memberID, ok := h.memberID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "token 无效"})
		return
	}
	limit, _ := strconv.Atoi(c.DefaultQuery("limit", "50"))
	rows, err := h.service.History(c.Request.Context(), memberID, limit)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "注单查询错误"})
		return
	}
	type historyRow struct {
		Bet
		IsSerial int `json:"IsSerial"`
	}
	out := make([]historyRow, len(rows))
	for i, row := range rows {
		row.BetNoName, out[i].IsSerial = serialListFields(row)
		out[i].Bet = row
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": out})
}

// Resolve the account plate without consulting request parameters. Only check
// policy on a confirmed missing configuration, at most once per page.
func (h *Handler) currentQuoteScope(c *gin.Context, gameID int) (quoteScope, bool) {
	memberID, name, valid := h.memberIdentity(c)
	handicapID, err := h.service.CurrentHandicap(c.Request.Context(), memberID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "报价查询错误"})
		return quoteScope{}, false
	}
	scope := quoteScope{handicapID: handicapID}
	_, checksIssuer := h.auth.(interface {
		ParseBridgeFor(string, string, ...string) (int64, string, bool)
	})
	if valid && checksIssuer && name != "" && len(c.Request.CookiesNamed("daxin_go_session")) == 1 {
		scope.goSource = sync.OnceValue(func() bool {
			db := h.service.db.WithContext(c.Request.Context())
			var account accountMoneyRow
			if err := db.Select("account", "custom_account", "handicap_id").
				Where("member_id = ? AND (account = ? OR custom_account = ?)", memberID, name, name).
				First(&account).Error; err != nil || account.HandicapID != handicapID {
				return false
			}
			decision, err := NewReadSourceHandler(db, "").Resolve(name, gameID)
			return err == nil && decision.Source == "go"
		})
	}
	return scope, true
}

// Quotes 返回整局下注页的权威期号、赔率和停押状态。
func (h *Handler) Quotes(c *gin.Context) {
	gameID := parseGameID(c, 0)
	scope, ok := h.currentQuoteScope(c, gameID)
	if !ok {
		return
	}
	data, err := h.service.quotes(c.Request.Context(), gameID, scope)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "报价查询错误"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

// Quote 返回与 Place 同一批判定得到的权威报价，供下注页只读展示。
func (h *Handler) Quote(c *gin.Context) {
	gameID := parseGameID(c, 0)
	betNo, _ := strconv.Atoi(firstNonEmpty(c.Query("bet_no"), c.Query("betNo"), c.Query("BetNo")))
	scope, ok := h.currentQuoteScope(c, gameID)
	if !ok {
		return
	}
	outcome, err := h.service.quote(c.Request.Context(), gameID, betNo, scope)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "报价查询错误"})
		return
	}
	if outcome.Status != 1 {
		c.JSON(http.StatusOK, gin.H{"Status": outcome.Status, "Data": outcome.Message})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": outcome.Data})
}

func (h *Handler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/bet")
	g.POST("/do", h.DoBet)
	g.GET("/history", h.History)
	r.GET("/App/GetBetChildList", h.BetChildList)
	g.GET("/quote", h.Quote)
	g.GET("/quotes", h.Quotes)
	// 原站 PC/H5 路径兼容；真正零改造上线还需外层游戏域注入 gameId。
	r.POST("/Bet/DoBet/", h.DoBet)
	r.POST("/Bet/DoBet", h.DoBet)
}
