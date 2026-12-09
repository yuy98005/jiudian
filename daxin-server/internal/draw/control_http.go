package draw

import (
	"crypto/subtle"
	"net/http"

	"github.com/gin-gonic/gin"
)

type ControlHandler struct {
	scheduler *Scheduler
	store     ControlStore
	adminKey  string
}

func NewControlHandler(scheduler *Scheduler, store ControlStore, adminKey string) *ControlHandler {
	return &ControlHandler{scheduler: scheduler, store: store, adminKey: adminKey}
}

func (h *ControlHandler) Status(c *gin.Context) {
	gameID, err := gameIDFromQuery(c)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "game_id 参数错误"})
		return
	}
	row, err := h.store.Get(c.Request.Context(), gameID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": row})
}

func (h *ControlHandler) writeControl(c *gin.Context, open bool) {
	if h.adminKey == "" {
		c.JSON(http.StatusServiceUnavailable, gin.H{"Status": 0, "Message": "人工开收盘未配置管理令牌"})
		return
	}
	if subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return
	}
	var body struct {
		GameID int    `json:"gameId"`
		Reason string `json:"reason"`
		Actor  string `json:"actor"`
	}
	if err := c.ShouldBindJSON(&body); err != nil || body.GameID == 0 {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "缺少 gameId"})
		return
	}
	if body.Actor == "" {
		body.Actor = "operator"
	}
	if err := h.scheduler.ControlGame(c.Request.Context(), body.GameID, open, body.Actor, body.Reason); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	row, err := h.store.Get(c.Request.Context(), body.GameID)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": row})
}

func (h *ControlHandler) Open(c *gin.Context)  { h.writeControl(c, true) }
func (h *ControlHandler) Close(c *gin.Context) { h.writeControl(c, false) }

func (h *ControlHandler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/draw/control")
	g.GET("", h.Status)
	g.POST("/open", h.Open)
	g.POST("/close", h.Close)
}
