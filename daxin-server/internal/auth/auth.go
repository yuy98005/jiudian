package auth

import (
	"errors"
	"net/http"
	"strings"
	"time"

	"daxin-server/internal/store"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
	"golang.org/x/crypto/bcrypt"
)

// Account 统一账户树模型（代理+会员同表）。
type Account struct {
	MemberID        int64   `gorm:"column:member_id;primaryKey" json:"MemberId"`
	Account         string  `gorm:"column:account" json:"Account"`
	PasswordHash    string  `gorm:"column:password_hash" json:"-"`
	Nickname        string  `gorm:"column:nickname" json:"Nickname"`
	ParentID        int64   `gorm:"column:parent_id" json:"ParentId"`
	ParentLevel     int     `gorm:"column:parent_level" json:"ParentLevel"`
	MemberLevel     int     `gorm:"column:member_level" json:"MemberLevel"`
	MoneyType       int16   `gorm:"column:money_type" json:"MoneyType"`
	Balance         float64 `gorm:"column:balance" json:"Balance"`
	Credit          float64 `gorm:"column:credit" json:"Credit"`
	TotalHoldRate   float64 `gorm:"column:total_hold_rate" json:"TotalHoldRate"`
	IsDisabled      bool    `gorm:"column:is_disabled" json:"IsDisabled"`
	IsLocked        bool    `gorm:"column:is_locked" json:"IsLocked"`
	IsPaused        bool    `gorm:"column:is_paused" json:"IsPaused"`
	CustomAccount   string  `gorm:"column:custom_account" json:"CustomAccount"`
	IsCustomAccount bool    `gorm:"column:is_custom_account" json:"IsCustomAccount"`
	MigratedFrom    string  `gorm:"column:migrated_from" json:"MigratedFrom"`
}

func (Account) TableName() string { return "accounts" }

type Handler struct {
	bridgeStateFile string
	st              *store.Store
	key             []byte
	allowEmpty      bool
	accessTTL       time.Duration
	refreshTTL      time.Duration
	now             func() time.Time
}

func (h *Handler) SetBridgeStateFile(path string) {
	h.bridgeStateFile = path
}

func NewHandler(st *store.Store, jwtSecret string, allowEmptyPassword ...bool) *Handler {
	allow := false
	if len(allowEmptyPassword) > 0 {
		allow = allowEmptyPassword[0]
	}
	return &Handler{
		st: st, key: []byte(jwtSecret), allowEmpty: allow,
		accessTTL: 2 * time.Hour, refreshTTL: 7 * 24 * time.Hour, now: time.Now,
	}
}

type tokenClaims struct {
	MemberID int64  `json:"mid"`
	Type     string `json:"typ"`
	jwt.RegisteredClaims
}

func (h *Handler) signToken(memberID int64, tokenType string, ttl time.Duration) (string, error) {
	now := h.now()
	claims := tokenClaims{
		MemberID: memberID,
		Type:     tokenType,
		RegisteredClaims: jwt.RegisteredClaims{
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(ttl)),
			Issuer:    "daxin-server",
		},
	}
	return jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString(h.key)
}

func (h *Handler) parseTypedToken(token string, wantType string) (int64, bool) {
	claims := &tokenClaims{}
	parsed, err := jwt.ParseWithClaims(token, claims, func(token *jwt.Token) (any, error) {
		if token.Method != jwt.SigningMethodHS256 {
			return nil, errors.New("unexpected signing method")
		}
		return h.key, nil
	}, jwt.WithIssuer("daxin-server"))
	if err != nil || !parsed.Valid || claims.Type != wantType || claims.MemberID <= 0 {
		return 0, false
	}
	return claims.MemberID, true
}

// ParseBridgeSessionCookie 供 bet Handler 通过接口调用。
func (h *Handler) ParseBridgeSessionCookie(value string, secret string) (int64, bool) {
	id, _, ok := h.ParseBridgeSessionValue(value, secret)
	return id, ok
}

// ParseBridgeSessionValue 供报表/注单 Handler 调用：返回 (member_id, 账号名, ok)。
func (h *Handler) ParseBridgeSessionValue(value string, secret string) (int64, string, bool) {
	id, name, _, ok := parseActiveBridgeSession(value, secret, h.bridgeStateFile, h.now())
	return id, name, ok
}

func (h *Handler) ParseBridgeFor(value, secret string, issuers ...string) (int64, string, bool) {
	id, name, issuer, ok := parseActiveBridgeSession(value, secret, h.bridgeStateFile, h.now())
	if ok {
		for _, allowed := range issuers {
			if issuer == allowed {
				return id, name, true
			}
		}
	}
	return 0, "", false
}

// ParseToken 校验标准 JWT access token（供 bet 等内部模块复用）。
func (h *Handler) ParseToken(token string) (int64, bool) {
	return h.parseTypedToken(token, "access")
}

// VerifyPassword bcrypt 校验。空哈希仅在显式开发兼容开关打开时放行，生产必须关闭。
func (h *Handler) VerifyPassword(account Account, password string) bool {
	if account.PasswordHash == "" {
		return h.allowEmpty
	}
	return bcrypt.CompareHashAndPassword([]byte(account.PasswordHash), []byte(password)) == nil
}

func (h *Handler) issuePair(memberID int64) (gin.H, error) {
	access, err := h.signToken(memberID, "access", h.accessTTL)
	if err != nil {
		return nil, err
	}
	refresh, err := h.signToken(memberID, "refresh", h.refreshTTL)
	if err != nil {
		return nil, err
	}
	return gin.H{
		"Token":        access,
		"RefreshToken": refresh,
		"TokenType":    "Bearer",
		"ExpiresIn":    int64(h.accessTTL / time.Second),
	}, nil
}

// Login POST /api/auth/login {account,password}。
func (h *Handler) Login(c *gin.Context) {
	var body struct {
		Account  string `json:"account"`
		Password string `json:"password"`
	}
	if err := c.ShouldBindJSON(&body); err != nil || body.Account == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少账号"})
		return
	}
	var acc Account
	if err := h.st.DB.Where("account = ?", body.Account).First(&acc).Error; err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号或密码错误"})
		return
	}
	if acc.IsDisabled {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号已停用"})
		return
	}
	if !h.VerifyPassword(acc, body.Password) {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号或密码错误"})
		return
	}
	pair, err := h.issuePair(acc.MemberID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "签发令牌失败"})
		return
	}
	pair["MemberId"] = acc.MemberID
	pair["Account"] = acc.Account
	pair["Balance"] = acc.Balance
	pair["MoneyType"] = acc.MoneyType
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": pair})
}

// Refresh POST /api/auth/refresh {refreshToken}。旋转 access+refresh，避免长期 access token 扩散。
func (h *Handler) Refresh(c *gin.Context) {
	var body struct {
		RefreshToken string `json:"refreshToken"`
	}
	if err := c.ShouldBindJSON(&body); err != nil || body.RefreshToken == "" {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少 refreshToken"})
		return
	}
	memberID, ok := h.parseTypedToken(body.RefreshToken, "refresh")
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "refreshToken 无效"})
		return
	}
	pair, err := h.issuePair(memberID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "签发令牌失败"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": pair})
}

// ChangePassword POST /api/auth/password。bcrypt 只在服务端哈希落库，绝不记录明文。
func (h *Handler) ChangePassword(c *gin.Context) {
	memberID, ok := h.memberID(c)
	if !ok {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "token 无效"})
		return
	}
	var body struct {
		OldPassword string `json:"oldPassword"`
		NewPassword string `json:"newPassword"`
	}
	if err := c.ShouldBindJSON(&body); err != nil || len(body.NewPassword) < 6 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "新密码至少 6 位"})
		return
	}
	var acc Account
	if err := h.st.DB.First(&acc, memberID).Error; err != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
		return
	}
	if !h.VerifyPassword(acc, body.OldPassword) {
		c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "原密码错误"})
		return
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(body.NewPassword), bcrypt.DefaultCost)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "密码哈希失败"})
		return
	}
	if err := h.st.DB.Model(&Account{}).Where("member_id = ?", memberID).
		Updates(map[string]any{"password_hash": string(hash), "updated_at": time.Now()}).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "密码更新失败"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": "密码已更新"})
}

func (h *Handler) memberID(c *gin.Context) (int64, bool) {
	auth := c.GetHeader("Authorization")
	if !strings.HasPrefix(auth, "Bearer ") {
		return 0, false
	}
	return h.ParseToken(strings.TrimPrefix(auth, "Bearer "))
}

// Balance GET /api/auth/balance（Authorization: Bearer token 或 ?account= 开发便捷）。
func (h *Handler) Balance(c *gin.Context) {
	var acc Account
	auth := c.GetHeader("Authorization")
	if strings.HasPrefix(auth, "Bearer ") {
		id, ok := h.ParseToken(strings.TrimPrefix(auth, "Bearer "))
		if !ok {
			c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "token 无效"})
			return
		}
		if err := h.st.DB.First(&acc, id).Error; err != nil {
			c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
			return
		}
	} else if name := c.Query("account"); name != "" {
		if err := h.st.DB.Where("account = ?", name).First(&acc).Error; err != nil {
			c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "账号不存在"})
			return
		}
	} else {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少鉴权"})
		return
	}
	c.JSON(http.StatusOK, gin.H{
		"Status": 1,
		"Data": gin.H{
			"Account":   acc.Account,
			"Balance":   acc.Balance,
			"Credit":    acc.Credit,
			"MoneyType": acc.MoneyType,
		},
	})
}

// RegisterRoutes 挂载认证路由。
func (h *Handler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/auth")
	g.POST("/login", h.Login)
	g.POST("/refresh", h.Refresh)
	g.POST("/password", h.ChangePassword)
	g.GET("/balance", h.Balance)
}
