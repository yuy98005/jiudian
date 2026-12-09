package ws

import (
	"encoding/json"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/gorilla/websocket"
)

const (
	writeWait      = 10 * time.Second
	pongWait       = 60 * time.Second
	pingPeriod     = 30 * time.Second
	maxMessageSize = 512
)

// Event 是推送给三端前端的统一信封；Data 目前为 draw.Period 或 draw.Result。
type Event struct {
	Type   string    `json:"type"`
	GameID int       `json:"gameId"`
	Data   any       `json:"data"`
	SentAt time.Time `json:"sentAt"`
}

type client struct {
	conn      *websocket.Conn
	send      chan []byte
	gameID    int
	closeOnce sync.Once
}

func (c *client) close() {
	c.closeOnce.Do(func() {
		close(c.send)
		_ = c.conn.Close()
	})
}

// Hub 按 gameID 分房间广播。当前单进程内存实现；后续多实例时可在 Broadcast 前接 Redis pub/sub。
type Hub struct {
	upgrader websocket.Upgrader
	mu       sync.RWMutex
	rooms    map[int]map[*client]struct{}
}

func originAllowed(r *http.Request) bool {
	origin := r.Header.Get("Origin")
	if origin == "" {
		return true // curl/后端探针等非浏览器客户端不带 Origin；浏览器 WS 一定会带。
	}
	u, err := url.Parse(origin)
	if err != nil || u.Host == "" {
		return false
	}
	if strings.EqualFold(u.Host, r.Host) {
		return true
	}
	switch strings.ToLower(u.Hostname()) {
	case "127.0.0.1", "localhost", "::1":
		return true
	default:
		return false
	}
}

func NewHub() *Hub {
	return &Hub{
		upgrader: websocket.Upgrader{
			ReadBufferSize:  1024,
			WriteBufferSize: 4096,
			// 浏览器跨站 WS 劫持防线：允许同源/本机开发端口；后续独立域名用配置白名单扩展。
			CheckOrigin: originAllowed,
		},
		rooms: make(map[int]map[*client]struct{}),
	}
}

func (h *Hub) addClient(c *client) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.rooms[c.gameID] == nil {
		h.rooms[c.gameID] = make(map[*client]struct{})
	}
	h.rooms[c.gameID][c] = struct{}{}
}

func (h *Hub) removeClient(c *client) {
	h.mu.Lock()
	if room := h.rooms[c.gameID]; room != nil {
		delete(room, c)
		if len(room) == 0 {
			delete(h.rooms, c.gameID)
		}
	}
	h.mu.Unlock()
	c.close()
}

func (h *Hub) ClientCount(gameID int) int {
	h.mu.RLock()
	defer h.mu.RUnlock()
	return len(h.rooms[gameID])
}

// Broadcast 非阻塞广播；慢客户端会被移除，避免拖垮期号调度。
// 发送期间持有读锁，removeClient 必须等读锁释放才能 close(send)，避免“发送到已关闭 channel”竞态。
func (h *Hub) Broadcast(gameID int, eventType string, data any) {
	payload, err := json.Marshal(Event{Type: eventType, GameID: gameID, Data: data, SentAt: time.Now()})
	if err != nil {
		return
	}
	var stale []*client
	h.mu.RLock()
	for c := range h.rooms[gameID] {
		select {
		case c.send <- payload:
		default:
			stale = append(stale, c)
		}
	}
	h.mu.RUnlock()

	for _, c := range stale {
		h.removeClient(c)
	}
}

// ServeHTTP 处理 GET /ws/draw?game_id=2001。
func (h *Hub) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	gameID, err := strconv.Atoi(r.URL.Query().Get("game_id"))
	if err != nil || gameID <= 0 {
		http.Error(w, "game_id 参数错误", http.StatusBadRequest)
		return
	}
	conn, err := h.upgrader.Upgrade(w, r, nil)
	if err != nil {
		return
	}
	c := &client{conn: conn, send: make(chan []byte, 32), gameID: gameID}
	h.addClient(c)
	go c.writePump()
	go c.readPump(h)
}

func (c *client) readPump(h *Hub) {
	defer h.removeClient(c)
	c.conn.SetReadLimit(maxMessageSize)
	_ = c.conn.SetReadDeadline(time.Now().Add(pongWait))
	c.conn.SetPongHandler(func(string) error {
		return c.conn.SetReadDeadline(time.Now().Add(pongWait))
	})
	for {
		if _, _, err := c.conn.ReadMessage(); err != nil {
			return
		}
	}
}

func (c *client) writePump() {
	ticker := time.NewTicker(pingPeriod)
	defer func() {
		ticker.Stop()
		_ = c.conn.Close()
	}()
	for {
		select {
		case message, ok := <-c.send:
			_ = c.conn.SetWriteDeadline(time.Now().Add(writeWait))
			if !ok {
				_ = c.conn.WriteMessage(websocket.CloseMessage, []byte{})
				return
			}
			if err := c.conn.WriteMessage(websocket.TextMessage, message); err != nil {
				return
			}
		case <-ticker.C:
			_ = c.conn.SetWriteDeadline(time.Now().Add(writeWait))
			if err := c.conn.WriteMessage(websocket.PingMessage, nil); err != nil {
				return
			}
		}
	}
}
