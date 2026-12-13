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

// Resolve 返回命中的最高优先级策略；没有命中时回退 sim。
func (h *ReadSourceHandler) Resolve(account string, gameID int) (readSourceDecision, error) {
	account = strings.ToLower(strings.TrimSpace(account))
	if account == "" {
		return readSourceDecision{Source: "sim"}, nil
	}
	var rows []struct {
		ID     int64
		Name   string
		Source string
		Reason string
	}
	err := h.db.Raw(`
		SELECT p.id, p.name, p.source, p.reason
		FROM read_source_policies p
		WHERE p.enabled
		  AND p.effective_from <= now()
		  AND (p.effective_to IS NULL OR p.effective_to > now())
		  AND (
		    NOT EXISTS (SELECT 1 FROM read_source_scopes s WHERE s.policy_id = p.id)
		    OR (
		      (NOT EXISTS (SELECT 1 FROM read_source_scopes s WHERE s.policy_id = p.id AND s.scope_type = 'account')
		       OR EXISTS (SELECT 1 FROM read_source_scopes s
		                  WHERE s.policy_id = p.id AND s.scope_type = 'account'
		                    AND lower(s.scope_value) = ?))
		      AND
		      (? = 0
		       OR NOT EXISTS (SELECT 1 FROM read_source_scopes s WHERE s.policy_id = p.id AND s.scope_type = 'game')
		       OR EXISTS (SELECT 1 FROM read_source_scopes s
		                  WHERE s.policy_id = p.id AND s.scope_type = 'game'
		                    AND s.scope_value = ?))
		    )
		  )
		ORDER BY p.priority DESC, p.id DESC
		LIMIT 1`, account, gameID, strconv.Itoa(gameID)).Scan(&rows).Error
	if err != nil {
		return readSourceDecision{}, err
	}
	if len(rows) == 0 {
		return readSourceDecision{Source: "sim"}, nil
	}
	return readSourceDecision{Source: rows[0].Source, PolicyID: rows[0].ID,
		Policy: rows[0].Name, Reason: rows[0].Reason}, nil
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
}
