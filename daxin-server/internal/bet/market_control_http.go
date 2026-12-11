package bet

import (
	"net/http"
	"slices"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

func (h *AdminOddsHandler) SetMarketStatus(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	var body struct {
		GameID        int   `json:"gameId"`
		MarketTypeIDs []int `json:"marketTypeIds"`
		IsPaused      *bool `json:"isPaused"`
	}
	if err := c.ShouldBindJSON(&body); err != nil || body.IsPaused == nil ||
		len(body.MarketTypeIDs) == 0 || len(body.MarketTypeIDs) > 500 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 2, "Message": "玩法停押参数错误"})
		return
	}
	gameType, _ := draw.GameType(body.GameID)
	known := make(map[int]bool)
	for _, row := range h.catalog.byGameType[gameType] {
		known[row.MarketTypeID] = true
	}
	for _, market := range body.MarketTypeIDs {
		if !known[market] {
			c.JSON(http.StatusBadRequest, gin.H{"Status": 2, "Message": "玩法不存在"})
			return
		}
	}
	slices.Sort(body.MarketTypeIDs)
	err := h.db.WithContext(c.Request.Context()).Transaction(func(tx *gorm.DB) error {
		for _, market := range slices.Compact(body.MarketTypeIDs) {
			if err := tx.Exec(`INSERT INTO game_market_controls (game_id, market_type_id, is_paused)
				VALUES (?, ?, ?) ON CONFLICT (game_id, market_type_id)
				DO UPDATE SET is_paused = EXCLUDED.is_paused`, body.GameID, market, *body.IsPaused).Error; err != nil {
				return err
			}
		}
		return nil
	})
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 2, "Message": "玩法停押保存失败"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1})
}
