package draw

import (
	"errors"
	"net/http"
	"strconv"

	"github.com/gin-gonic/gin"
)

type Handler struct {
	service *Service
}

func NewHandler(service *Service) *Handler {
	return &Handler{service: service}
}

func queryAny(c *gin.Context, keys ...string) string {
	for _, key := range keys {
		if value := c.Query(key); value != "" {
			return value
		}
	}
	return ""
}

func gameIDFromQuery(c *gin.Context) (int, error) {
	raw := queryAny(c, "game_id", "gameId", "GameId")
	if raw == "" {
		return 2001, nil
	}
	return strconv.Atoi(raw)
}

func (h *Handler) Current(c *gin.Context) {
	gameID, err := gameIDFromQuery(c)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "game_id 参数错误"})
		return
	}
	period, err := h.service.CurrentPeriod(c.Request.Context(), gameID)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": period})
}

func (h *Handler) Result(c *gin.Context) {
	gameID, err := gameIDFromQuery(c)
	if err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": "game_id 参数错误"})
		return
	}
	periodNo := queryAny(c, "period_no", "periodNo", "PeriodNo")
	result, err := h.service.Result(c.Request.Context(), gameID, periodNo)
	if err != nil {
		if errors.Is(err, ErrPeriodNotDrawn) {
			c.JSON(http.StatusOK, gin.H{"Status": 0, "Message": "期号未开奖"})
			return
		}
		c.JSON(http.StatusBadRequest, gin.H{"Status": 0, "Message": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": result})
}

func (h *Handler) RegisterRoutes(r *gin.Engine) {
	g := r.Group("/api/draw")
	g.GET("/current", h.Current)
	g.GET("/result", h.Result)
}
