package ws

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/gorilla/websocket"
)

func TestHubBroadcastsEventToSubscribedGameRoom(t *testing.T) {
	hub := NewHub()
	server := httptest.NewServer(http.HandlerFunc(hub.ServeHTTP))
	defer server.Close()

	wsURL := "ws" + strings.TrimPrefix(server.URL, "http") + "?game_id=2001"
	conn, _, err := websocket.DefaultDialer.Dial(wsURL, nil)
	if err != nil {
		t.Fatalf("dial: %v", err)
	}
	defer conn.Close()

	deadline := time.Now().Add(2 * time.Second)
	for hub.ClientCount(2001) == 0 && time.Now().Before(deadline) {
		time.Sleep(10 * time.Millisecond)
	}
	if hub.ClientCount(2001) != 1 {
		t.Fatalf("ClientCount=%d, want 1", hub.ClientCount(2001))
	}

	hub.Broadcast(2001, "period_tick", map[string]any{"PeriodNo": "20261209001", "DrawCd": 12})
	_ = conn.SetReadDeadline(time.Now().Add(2 * time.Second))
	_, payload, err := conn.ReadMessage()
	if err != nil {
		t.Fatalf("ReadMessage: %v", err)
	}
	var event struct {
		Type   string         `json:"type"`
		GameID int            `json:"gameId"`
		Data   map[string]any `json:"data"`
	}
	if err := json.Unmarshal(payload, &event); err != nil {
		t.Fatalf("unmarshal event: %v", err)
	}
	if event.Type != "period_tick" || event.GameID != 2001 || event.Data["PeriodNo"] != "20261209001" {
		t.Fatalf("unexpected event: %+v", event)
	}
}

func TestOriginAllowed(t *testing.T) {
	req := httptest.NewRequest(http.MethodGet, "http://127.0.0.1:19000/ws/draw", nil)
	req.Header.Set("Origin", "http://127.0.0.1:18084")
	if !originAllowed(req) {
		t.Fatal("loopback development origin rejected")
	}
	req.Header.Set("Origin", "https://evil.example")
	if originAllowed(req) {
		t.Fatal("cross-site origin unexpectedly allowed")
	}
	req.Header.Set("Origin", "http://127.0.0.1:19000")
	if !originAllowed(req) {
		t.Fatal("same origin rejected")
	}
}

func TestHubRejectsInvalidGameID(t *testing.T) {
	hub := NewHub()
	server := httptest.NewServer(http.HandlerFunc(hub.ServeHTTP))
	defer server.Close()

	wsURL := "ws" + strings.TrimPrefix(server.URL, "http") + "?game_id=abc"
	_, response, err := websocket.DefaultDialer.Dial(wsURL, nil)
	if err == nil {
		t.Fatal("expected websocket handshake failure")
	}
	if response == nil || response.StatusCode != http.StatusBadRequest {
		t.Fatalf("response=%v, want 400", response)
	}
}
