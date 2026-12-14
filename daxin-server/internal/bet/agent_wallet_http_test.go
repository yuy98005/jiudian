package bet

import (
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
)

// 批量钱包端点集成测试：代理端账户树桥接的数据源。

func setupWalletHandler(t *testing.T, tx *gorm.DB) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)
	r := gin.New()
	h := NewMemberLedgerHandler(tx, "qa-token")
	h.RegisterRoutes(r)
	return r
}

func TestAgentWalletsBatchRead(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	suffix := time.Now().UnixNano()
	nameA := fmt.Sprintf("awta_%d", suffix)
	nameB := fmt.Sprintf("awtb_%d", suffix)
	var idA, idB int64
	if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, balance, credit, money_type)
		VALUES (?, ?, 11, 1234.5, 2000, 1) RETURNING member_id`, nameA, nameA).Scan(&idA).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, balance, credit, money_type)
		VALUES (?, ?, 3, 88.25, 500, 2) RETURNING member_id`, nameB, nameB).Scan(&idB).Error; err != nil {
		t.Fatal(err)
	}
	r := setupWalletHandler(t, tx)
	req := httptest.NewRequest("GET", fmt.Sprintf("/api/internal/agent/wallets?accounts=%s,%s,ghost_not_exist", nameA, nameB), nil)
	req.Header.Set("X-Admin-Token", "qa-token")
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	if w.Code != 200 {
		t.Fatalf("status=%d body=%s", w.Code, w.Body.String())
	}
	var payload struct {
		Status int `json:"Status"`
		Data   struct {
			Wallets []struct {
				Account   string  `json:"Account"`
				MemberID  int64   `json:"MemberId"`
				Balance   float64 `json:"Balance"`
				Credit    float64 `json:"Credit"`
				MoneyType int16   `json:"MoneyType"`
			} `json:"Wallets"`
			Missing []string `json:"Missing"`
		} `json:"Data"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &payload); err != nil {
		t.Fatal(err)
	}
	if payload.Status != 1 {
		t.Fatalf("Status=%d body=%s", payload.Status, w.Body.String())
	}
	if len(payload.Data.Wallets) != 2 {
		t.Fatalf("wallets=%d body=%s", len(payload.Data.Wallets), w.Body.String())
	}
	byAccount := map[string]struct {
		MemberID  int64
		Balance   float64
		Credit    float64
		MoneyType int16
	}{}
	for _, row := range payload.Data.Wallets {
		byAccount[row.Account] = struct {
			MemberID  int64
			Balance   float64
			Credit    float64
			MoneyType int16
		}{row.MemberID, row.Balance, row.Credit, row.MoneyType}
	}
	a, ok := byAccount[nameA]
	if !ok {
		t.Fatalf("missing %s in %s", nameA, w.Body.String())
	}
	if a.MemberID != idA || a.Balance != 1234.5 || a.Credit != 2000 || a.MoneyType != 1 {
		t.Fatalf("row A mismatch: %+v", a)
	}
	b, ok := byAccount[nameB]
	if !ok || b.Balance != 88.25 || b.Credit != 500 || b.MoneyType != 2 {
		t.Fatalf("row B mismatch: %+v", b)
	}
	if len(payload.Data.Missing) != 1 || payload.Data.Missing[0] != "ghost_not_exist" {
		t.Fatalf("missing mismatch: %+v", payload.Data.Missing)
	}
}

func TestAgentWalletsRejectsBadInput(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	r := setupWalletHandler(t, tx)
	// 空 accounts
	req := httptest.NewRequest("GET", "/api/internal/agent/wallets", nil)
	req.Header.Set("X-Admin-Token", "qa-token")
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	var payload struct {
		Status int `json:"Status"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &payload); err != nil {
		t.Fatal(err)
	}
	if payload.Status != 2 {
		t.Fatalf("empty accounts should be Status 2, got %d body=%s", payload.Status, w.Body.String())
	}
	// 无令牌
	req2 := httptest.NewRequest("GET", "/api/internal/agent/wallets?accounts=x", nil)
	w2 := httptest.NewRecorder()
	r.ServeHTTP(w2, req2)
	if w2.Code != 401 {
		t.Fatalf("no token should be 401, got %d", w2.Code)
	}
}
