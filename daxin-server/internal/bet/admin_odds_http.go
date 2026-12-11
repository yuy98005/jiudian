package bet

import (
	"crypto/subtle"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type AdminOddsHandler struct {
	db       *gorm.DB
	catalog  *OddsCatalog
	adminKey string
}

type adminOddsItem struct {
	GameID   int             `json:"gameId"`
	BetNo    int             `json:"betNo"`
	Odds     decimal.Decimal `json:"odds"`
	IsPaused int16           `json:"isPaused"`
}

func NewAdminOddsHandler(db *gorm.DB, catalog *OddsCatalog, adminKey string) *AdminOddsHandler {
	return &AdminOddsHandler{db: db, catalog: catalog, adminKey: adminKey}
}

func (h *AdminOddsHandler) authorized(c *gin.Context) bool {
	if h.adminKey == "" {
		c.JSON(http.StatusServiceUnavailable, gin.H{"Status": 0, "Message": "调赔接口未配置管理令牌"})
		return false
	}
	if subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return false
	}
	return true
}

// Upsert POST /api/admin/odds。写库后下一次下注事务即时生效，无需重启。
func (h *AdminOddsHandler) Upsert(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	var body struct {
		GameID   int             `json:"gameId"`
		BetNo    int             `json:"betNo"`
		Odds     decimal.Decimal `json:"odds"`
		IsPaused int16           `json:"isPaused"`
		Actor    string          `json:"actor"`
		Items    []adminOddsItem `json:"items"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "调赔参数错误"})
		return
	}
	items := body.Items
	batch := len(items) != 0
	if !batch {
		items = []adminOddsItem{{GameID: body.GameID, BetNo: body.BetNo, Odds: body.Odds, IsPaused: body.IsPaused}}
	}
	if len(items) == 0 || len(items) > 500 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "调赔参数错误"})
		return
	}
	for i := range items {
		item := &items[i]
		if item.GameID == 0 || item.BetNo == 0 || !item.Odds.IsPositive() {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "调赔参数错误"})
			return
		}
		if item.IsPaused != 0 && item.IsPaused != 1 {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "isPaused 只能是 0/1"})
			return
		}
		if _, exists := h.catalog.Lookup(item.GameID, item.BetNo); !exists {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "投注项不存在"})
			return
		}
		item.Odds = item.Odds.Round(4)
	}
	if body.Actor == "" {
		body.Actor = "operator"
	}
	updated := make([]gin.H, 0, len(items))
	now := time.Now()
	err := h.db.Transaction(func(tx *gorm.DB) error {
		for _, item := range items {
			row := gameOddsOverride{GameID: item.GameID, BetNo: item.BetNo, Odds: item.Odds, IsPaused: item.IsPaused, UpdatedBy: body.Actor}
			if err := tx.Clauses(clause.OnConflict{
				Columns:   []clause.Column{{Name: "game_id"}, {Name: "bet_no"}},
				DoUpdates: clause.AssignmentColumns([]string{"odds", "is_paused", "updated_by", "updated_at"}),
			}).Create(&row).Error; err != nil {
				return err
			}
			updated = append(updated, gin.H{"GameId": item.GameID, "BetNo": item.BetNo, "Odds": item.Odds, "IsPaused": item.IsPaused, "UpdatedBy": body.Actor, "UpdatedAt": now})
		}
		return nil
	})
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	data := interface{}(gin.H{"Updated": len(updated), "Items": updated})
	if !batch {
		data = updated[0]
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

// List GET /api/admin/odds?gameId=2001。
func (h *AdminOddsHandler) List(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	query := h.db.Model(&gameOddsOverride{})
	if gameID := c.Query("gameId"); gameID != "" {
		query = query.Where("game_id = ?", gameID)
	}
	var rows []gameOddsOverride
	if err := query.Order("game_id,bet_no").Limit(1000).Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": rows})
}

func (h *AdminOddsHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/admin/odds")
	g.GET("", h.List)
	g.POST("", h.Upsert)
	g.POST("/market-status", h.SetMarketStatus)
}
