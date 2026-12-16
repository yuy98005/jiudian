package bet

import (
	"crypto/subtle"
	"net/http"
	"strconv"
	"strings"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// ReadSourceHandler 按数据库策略回答某个账号/游戏应读 Go 还是 sim。
// 过渡期由 sim 在渲染前查询；策略表取代环境变量白名单。
type ReadSourceHandler struct {
	db       *gorm.DB
	adminKey string
}

func NewReadSourceHandler(db *gorm.DB, adminKey string) *ReadSourceHandler {
	return &ReadSourceHandler{db: db, adminKey: adminKey}
}

func (h *ReadSourceHandler) authorized(c *gin.Context) bool {
	if h.adminKey == "" {
		c.JSON(http.StatusServiceUnavailable, gin.H{"Status": 0, "Message": "读源接口未配置管理令牌"})
		return false
	}
	if subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return false
	}
	return true
}

type readSourceDecision struct {
	Source   string `json:"Source"`
	PolicyID int64  `json:"PolicyId"`
	Policy   string `json:"Policy"`
	Reason   string `json:"Reason"`
}

// readSourceRule 是内存中的一条读源策略；Accounts/Games 为 nil 表示不限。
type readSourceRule struct {
	ID       int64
	Name     string
	Source   string
	Reason   string
	Priority int
	Accounts map[string]bool
	Games    map[string]bool
}

// loadRules 读取启用且在生效期内的策略与范围，按 priority desc, id desc 排序。
func (h *ReadSourceHandler) loadRules() ([]readSourceRule, error) {
	var policies []struct {
		ID       int64
		Name     string
		Source   string
		Reason   string
		Priority int
	}
	err := h.db.Raw(`
		SELECT id, name, source, reason, priority
		FROM read_source_policies
		WHERE enabled
		  AND effective_from <= now()
		  AND (effective_to IS NULL OR effective_to > now())
		ORDER BY priority DESC, id DESC`).Scan(&policies).Error
	if err != nil {
		return nil, err
	}
	rules := make([]readSourceRule, 0, len(policies))
	byID := make(map[int64]*readSourceRule, len(policies))
	for _, p := range policies {
		rules = append(rules, readSourceRule{ID: p.ID, Name: p.Name, Source: p.Source,
			Reason: p.Reason, Priority: p.Priority})
	}
	for i := range rules {
		byID[rules[i].ID] = &rules[i]
	}
	var scopes []struct {
		PolicyID   int64
		ScopeType  string
		ScopeValue string
	}
	if err := h.db.Raw(`SELECT policy_id, scope_type, scope_value FROM read_source_scopes`).Scan(&scopes).Error; err != nil {
		return nil, err
	}
	for _, s := range scopes {
		rule, ok := byID[s.PolicyID]
		if !ok {
			continue
		}
		switch s.ScopeType {
		case "account":
			if rule.Accounts == nil {
				rule.Accounts = map[string]bool{}
			}
			rule.Accounts[strings.ToLower(strings.TrimSpace(s.ScopeValue))] = true
		case "game":
			if rule.Games == nil {
				rule.Games = map[string]bool{}
			}
			rule.Games[strings.TrimSpace(s.ScopeValue)] = true
		}
	}
	return rules, nil
}

// matchRule 返回命中的最高优先级策略；gameID=0（账本/余额）忽略游戏范围。
func matchRule(rules []readSourceRule, account string, gameID int) readSourceDecision {
	account = strings.ToLower(strings.TrimSpace(account))
	if account == "" {
		return readSourceDecision{Source: "sim"}
	}
	game := strconv.Itoa(gameID)
	for _, rule := range rules {
		if rule.Accounts != nil && !rule.Accounts[account] {
			continue
		}
		if gameID != 0 && rule.Games != nil && !rule.Games[game] {
			continue
		}
		return readSourceDecision{Source: rule.Source, PolicyID: rule.ID,
			Policy: rule.Name, Reason: rule.Reason}
	}
	return readSourceDecision{Source: "sim"}
}

// Resolve 返回命中的最高优先级策略；没有命中时回退 sim。
func (h *ReadSourceHandler) Resolve(account string, gameID int) (readSourceDecision, error) {
	rules, err := h.loadRules()
	if err != nil {
		return readSourceDecision{}, err
	}
	return matchRule(rules, account, gameID), nil
}

// DecideBatch GET /api/internal/member/read-source/batch?accounts=a,b,c[&game_id=]
// 供代理/管理端即时注单逐账户裁决：一次请求返回多个账号的来源。
func (h *ReadSourceHandler) DecideBatch(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	gameID, _ := strconv.Atoi(c.DefaultQuery("game_id", "0"))
	rules, err := h.loadRules()
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "读源策略查询错误"})
		return
	}
	decisions := gin.H{}
	seen := map[string]bool{}
	for _, part := range strings.Split(c.Query("accounts"), ",") {
		name := strings.ToLower(strings.TrimSpace(part))
		if name == "" || seen[name] {
			continue
		}
		seen[name] = true
		decisions[name] = matchRule(rules, name, gameID).Source
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{"Decisions": decisions}})
}

// Decide GET /api/internal/member/read-source?account=NAME[&game_id=2202]
func (h *ReadSourceHandler) Decide(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	account := c.Query("account")
	if account == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号"})
		return
	}
	gameID, _ := strconv.Atoi(c.DefaultQuery("game_id", "0"))
	decision, err := h.Resolve(account, gameID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "读源策略查询错误"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": decision})
}

func (h *ReadSourceHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/internal/member")
	g.GET("/read-source", h.Decide)
	g.GET("/read-source/batch", h.DecideBatch)
}
