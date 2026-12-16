package bet

import (
	"testing"

	"encoding/json"
	"github.com/gin-gonic/gin"
	"net/http"
	"net/http/httptest"
)

func TestReadSourceResolution(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	if err := tx.Exec(`DELETE FROM read_source_policies`).Error; err != nil {
		t.Fatal(err)
	}

	if err := tx.Exec(`INSERT INTO read_source_policies (name, source, priority, reason, updated_by)
		VALUES ('qa-canary', 'go', 200, 'qa', 'test')`).Error; err != nil {
		t.Fatal(err)
	}
	var policyID int64
	if err := tx.Raw(`SELECT id FROM read_source_policies WHERE name = 'qa-canary'`).Scan(&policyID).Error; err != nil {
		t.Fatal(err)
	}
	for _, game := range []string{"2202", "2300"} {
		if err := tx.Exec(`INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
			VALUES (?, 'game', ?)`, policyID, game).Error; err != nil {
			t.Fatal(err)
		}
	}
	for _, account := range []string{"hyqa01", "hyqa02"} {
		if err := tx.Exec(`INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
			VALUES (?, 'account', ?)`, policyID, account).Error; err != nil {
			t.Fatal(err)
		}
	}
	handler := NewReadSourceHandler(tx, "source-token")
	check := func(account string, game int, want string) readSourceDecision {
		t.Helper()
		decision, err := handler.Resolve(account, game)
		if err != nil {
			t.Fatal(err)
		}
		if decision.Source != want {
			t.Fatalf("%s/%d source=%s want %s (%+v)", account, game, decision.Source, want, decision)
		}
		return decision
	}
	check("hyqa01", 2202, "go")
	check("HYQA02", 2300, "go")
	check("hyqa01", 0, "go")     // 账本读取按账号命中
	check("hyqa01", 2001, "sim") // 未列入的游戏
	check("other", 2202, "sim")  // 未列入的账号
	check("", 2202, "sim")

	// 更高优先级策略可以把某个账号切回 sim。
	if err := tx.Exec(`INSERT INTO read_source_policies (name, source, priority, reason, updated_by)
		VALUES ('qa-pin-sim', 'sim', 300, 'qa', 'test')`).Error; err != nil {
		t.Fatal(err)
	}
	var pinID int64
	if err := tx.Raw(`SELECT id FROM read_source_policies WHERE name = 'qa-pin-sim'`).Scan(&pinID).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
		VALUES (?, 'account', 'hyqa02')`, pinID).Error; err != nil {
		t.Fatal(err)
	}
	check("hyqa02", 2202, "sim")
	check("hyqa01", 2202, "go")

	// 停用策略后回退 sim。
	if err := tx.Exec(`UPDATE read_source_policies SET enabled = false WHERE name = 'qa-canary'`).Error; err != nil {
		t.Fatal(err)
	}
	check("hyqa01", 2202, "sim")

	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewReadSourceHandler(tx, "source-token").RegisterRoutes(router)
	req := httptest.NewRequest(http.MethodGet, "/api/internal/member/read-source?account=hyqa02&game_id=2202", nil)
	req.Header.Set("X-Admin-Token", "source-token")
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("http=%d body=%s", rec.Code, rec.Body.String())
	}
	var body struct {
		Status int
		Data   readSourceDecision
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	if body.Status != 1 || body.Data.Source != "sim" {
		t.Fatalf("unexpected body: %+v", body)
	}
	t.Logf("read-source resolution ok, pinned=%+v", body.Data)
}

func TestReadSourceBatch(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	if err := tx.Exec(`DELETE FROM read_source_policies`).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO read_source_policies (name, source, priority, reason, updated_by)
		VALUES ('all-go', 'go', 300, 'qa', 'test')`).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO read_source_policies (name, source, priority, reason, updated_by)
		VALUES ('pin-sim', 'sim', 400, 'qa', 'test')`).Error; err != nil {
		t.Fatal(err)
	}
	var pinID int64
	if err := tx.Raw(`SELECT id FROM read_source_policies WHERE name = 'pin-sim'`).Scan(&pinID).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
		VALUES (?, 'account', 'hyqa02')`, pinID).Error; err != nil {
		t.Fatal(err)
	}

	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewReadSourceHandler(tx, "source-token").RegisterRoutes(router)
	req := httptest.NewRequest(http.MethodGet,
		"/api/internal/member/read-source/batch?accounts=hyqa01,HYQA02,hyqa03,hyqa01&game_id=2202", nil)
	req.Header.Set("X-Admin-Token", "source-token")
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("http=%d body=%s", rec.Code, rec.Body.String())
	}
	var body struct {
		Status int
		Data   struct {
			Decisions map[string]string
		}
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	want := map[string]string{"hyqa01": "go", "hyqa02": "sim", "hyqa03": "go"}
	if body.Status != 1 || len(body.Data.Decisions) != len(want) {
		t.Fatalf("unexpected body: %s", rec.Body.String())
	}
	for account, source := range want {
		if body.Data.Decisions[account] != source {
			t.Fatalf("%s=%s want %s (%+v)", account, body.Data.Decisions[account], source, body.Data.Decisions)
		}
	}
	t.Logf("read-source batch ok: %+v", body.Data.Decisions)
}
