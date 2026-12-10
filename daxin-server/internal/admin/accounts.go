package admin

import (
	"crypto/subtle"
	"net/http"
	"strconv"

	"daxin-server/internal/auth"
	"daxin-server/internal/store"

	"github.com/gin-gonic/gin"
)

// AccountHandler 管理端/代理端账户树只读查询（第一阶段接 Go）。
// 权限：管理令牌 X-Admin-Token 或代理 JWT（Bearer）。
type AccountHandler struct {
	st       *store.Store
	adminKey string
	auth     *auth.Handler
}

func NewAccountHandler(st *store.Store, adminKey string, authHandler *auth.Handler) *AccountHandler {
	return &AccountHandler{st: st, adminKey: adminKey, auth: authHandler}
}

func (h *AccountHandler) authorized(c *gin.Context) bool {
	if h.adminKey != "" && subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) == 1 {
		return true
	}
	token := ""
	if raw := c.GetHeader("Authorization"); len(raw) > 7 && raw[:7] == "Bearer " {
		token = raw[7:]
	}
	if token != "" && h.auth != nil {
		if _, ok := h.auth.ParseToken(token); ok {
			return true
		}
	}
	return false
}

// List GET /api/admin/accounts?parent_id=&level=&account=&page=&size=
func (h *AccountHandler) List(c *gin.Context) {
	if !h.authorized(c) {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未授权"})
		return
	}
	q := h.st.DB.WithContext(c.Request.Context()).Model(&auth.Account{})
	if raw := c.Query("parent_id"); raw != "" {
		if pid, err := strconv.ParseInt(raw, 10, 64); err == nil {
			q = q.Where("parent_id = ?", pid)
		}
	}
	if raw := c.Query("level"); raw != "" {
		if lv, err := strconv.Atoi(raw); err == nil {
			q = q.Where("member_level = ?", lv)
		}
	}
	if raw := c.Query("account"); raw != "" {
		q = q.Where("account LIKE ? OR custom_account LIKE ?", "%"+raw+"%", "%"+raw+"%")
	}
	if raw := c.Query("status"); raw != "" {
		switch raw {
		case "disabled":
			q = q.Where("is_disabled = true")
		case "locked":
			q = q.Where("is_locked = true")
		case "paused":
			q = q.Where("is_paused = true")
		case "active":
			q = q.Where("is_disabled = false AND is_locked = false")
		}
	}
	var total int64
	if err := q.Count(&total).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	page, _ := strconv.Atoi(c.DefaultQuery("page", "1"))
	size, _ := strconv.Atoi(c.DefaultQuery("size", "50"))
	if page < 1 {
		page = 1
	}
	if size < 1 || size > 200 {
		size = 50
	}
	var rows []auth.Account
	if err := q.Order("member_level, member_id").Offset((page - 1) * size).Limit(size).Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"Rows": rows, "Total": total, "Page": page, "Size": size,
	}})
}

// Detail GET /api/admin/accounts/:member_id
func (h *AccountHandler) Detail(c *gin.Context) {
	if !h.authorized(c) {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "未授权"})
		return
	}
	mid, err := strconv.ParseInt(c.Param("member_id"), 10, 64)
	if err != nil || mid <= 0 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "member_id 参数错误"})
		return
	}
	var row auth.Account
	if err := h.st.DB.WithContext(c.Request.Context()).Where("member_id = ?", mid).First(&row).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"Status": 0, "Message": "账号不存在"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": row})
}

// RegisterRoutes 挂载账户树只读接口。
func (h *AccountHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/admin")
	g.GET("/accounts", h.List)
	g.GET("/accounts/:member_id", h.Detail)
}
