package bet

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 迁移注单导入集成测试：未结注单搬迁 + 快照重算 + 幂等 + 结算接管。

func setupMigrationHandler(t *testing.T, tx *gorm.DB) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)
	r := gin.New()
	odds, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	h := NewMigrationHandler(tx, "qa-token", odds)
	h.now = func() time.Time { return time.Date(2026, 1, 5, 10, 0, 0, 0, time.Local) }
	h.RegisterRoutes(r)
	return r
}

func postImport(t *testing.T, r *gin.Engine, body string, token string) (int, map[string]any) {
	t.Helper()
	req := httptest.NewRequest("POST", "/api/internal/migration/import-bets", bytes.NewBufferString(body))
	req.Header.Set("Content-Type", "application/json")
	if token != "" {
		req.Header.Set("X-Admin-Token", token)
	}
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	var payload map[string]any
	_ = json.Unmarshal(w.Body.Bytes(), &payload)
	return w.Code, payload
}

func importResults(t *testing.T, payload map[string]any) []map[string]any {
	t.Helper()
	data, ok := payload["Data"].(map[string]any)
	if !ok {
		t.Fatalf("no Data in payload: %v", payload)
	}
	raw, _ := json.Marshal(data["Results"])
	var rows []map[string]any
	if err := json.Unmarshal(raw, &rows); err != nil {
		t.Fatalf("results shape: %v", err)
	}
	return rows
}

func migrationChainAccounts(t *testing.T, tx *gorm.DB, tag string) (memberID int64, memberName string) {
	t.Helper()
	lv1 := createBetChainAccount(t, tx, 2, 0, 0, "100000", "90")
	lv3 := createBetChainAccount(t, tx, 3, lv1, 2, "100000", "80")
	memberName = fmt.Sprintf("mig_%s_%d", tag, time.Now().UnixNano())
	err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, parent_level, balance, total_hold_rate, handicap_id)
		VALUES (?, ?, 11, ?, 3, 945, 0, 1) RETURNING member_id`, memberName, memberName, lv3).Scan(&memberID).Error
	if err != nil {
		t.Fatalf("create member: %v", err)
	}
	return memberID, memberName
}

func TestMigrationImportBetAndSettlementTakeover(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID, memberName := migrationChainAccounts(t, tx, "tk")
	r := setupMigrationHandler(t, tx)

	serial := time.Now().UnixNano()/1000 + 41000000000000000%1000000
	body := fmt.Sprintf(`{"Bets":[{
		"SerialNo": %d, "Account": "%s", "GameId": 2001, "PeriodNo": "20200101001",
		"BetNo": 201201, "BetNoName": "冠军 小", "Odds": 1.9827,
		"BetMoney": 55, "UnitCount": 1, "TotalMoney": 55, "HandicapId": 1,
		"BetTime": "2020-01-01 10:00:00"
	}]}`, serial, memberName)
	code, payload := postImport(t, r, body, "qa-token")
	if code != 200 {
		t.Fatalf("status=%d", code)
	}
	rows := importResults(t, payload)
	if len(rows) != 1 || rows[0]["Outcome"] != "imported" {
		t.Fatalf("rows=%v", rows)
	}
	if shares, _ := rows[0]["Shares"].(float64); shares < 3 {
		t.Fatalf("shares=%v want >=3 (member+lv3+lv1)", rows[0])
	}

	// 注单行：未结、源期号、源时间、快照标记
	var betRow Bet
	if err := tx.Where("serial_no = ?", serial).First(&betRow).Error; err != nil {
		t.Fatal(err)
	}
	if betRow.SettleStatus != 0 || betRow.BetStatus != 1 {
		t.Fatalf("bet status: %+v", betRow)
	}
	if betRow.CreatedAt.Format("2006-01-02 15:04:05") != "2020-01-01 10:00:00" {
		t.Fatalf("created_at=%v want source time", betRow.CreatedAt)
	}
	if betRow.MemberID != memberID {
		t.Fatalf("member mismatch: %d vs %d", betRow.MemberID, memberID)
	}

	// 不扣余额、不写 bet 流水（期初余额已扣）
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("945")) {
		t.Fatalf("balance=%s want 945 (untouched)", account.Balance)
	}
	var betLogCount int64
	tx.Model(&balanceLog{}).Where("member_id = ? AND change_type='bet'", memberID).Count(&betLogCount)
	if betLogCount != 0 {
		t.Fatalf("bet balance logs=%d want 0", betLogCount)
	}

	// 幂等：同 serial 重跑 duplicate，无第二行
	code, payload = postImport(t, r, body, "qa-token")
	rows = importResults(t, payload)
	if len(rows) != 1 || rows[0]["Outcome"] != "duplicate" {
		t.Fatalf("rerun rows=%v", rows)
	}
	var betCount int64
	tx.Model(&Bet{}).Where("serial_no = ?", serial).Count(&betCount)
	if betCount != 1 {
		t.Fatalf("bet rows=%d want 1", betCount)
	}

	// 结算接管：号码 6 冠 1 → 冠军小赢（6 为小）
	numbers := []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}
	drawTS, _ := draw.PeriodDrawUnix(2001, "20200101001")
	provider := &fakeDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: "20200101001"},
		result: &draw.Result{GameID: 2001, PeriodNo: "20200101001", Numbers: numbers, DrawTime: time.Unix(drawTS, 0)},
	}
	settlement := NewSettlementService(tx, provider, nil)
	settlement.now = func() time.Time { return time.Date(2026, 1, 5, 10, 0, 0, 0, time.Local) }
	settled, err := settlement.SettleDue(context.Background())
	if err != nil {
		t.Fatalf("settle: %v", err)
	}
	if settled != 1 {
		t.Fatalf("settled=%d want 1", settled)
	}
	if err := tx.Where("serial_no = ?", serial).First(&betRow).Error; err != nil {
		t.Fatal(err)
	}
	if betRow.SettleStatus != 1 || betRow.ResultStatus != "赢" {
		t.Fatalf("settled bet: %+v", betRow)
	}
	// 派彩入账：945 + 赢 55*(1.9827-1)=54.0485 + 退水 55*0.865%=0.4757... 精确值按引擎
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.GreaterThan(decimal.RequireFromString("945")) {
		t.Fatalf("balance=%s want >945 after payout", account.Balance)
	}
	var payoutCount int64
	tx.Model(&balanceLog{}).Where("member_id = ? AND change_type='payout'", memberID).Count(&payoutCount)
	if payoutCount != 1 {
		t.Fatalf("payout logs=%d want 1", payoutCount)
	}
}

func TestMigrationImportRejections(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	_, memberName := migrationChainAccounts(t, tx, "rj")
	r := setupMigrationHandler(t, tx)
	serial := time.Now().UnixNano()/1000 + 42000000000000000%1000000

	cases := []struct {
		name   string
		mutate func(map[string]any)
		want   string
	}{
		{"missing-account", func(m map[string]any) { m["Account"] = "ghost_none" }, "账户不存在"},
		{"bad-time", func(m map[string]any) { m["BetTime"] = "garbage" }, "BetTime 格式错误"},
		{"zero-odds", func(m map[string]any) { m["Odds"] = 0 }, "赔率或金额非正数"},
		{"bad-serial", func(m map[string]any) { m["SerialNo"] = -5 }, "serial_no 无效"},
		{"unsupported-bet", func(m map[string]any) { m["BetNo"] = 999999 }, "玩法未接入后端结算"},
	}
	for i, tc := range cases {
		item := map[string]any{
			"SerialNo": serial + int64(i) + 1, "Account": memberName, "GameId": 2001,
			"PeriodNo": "20200101001", "BetNo": 201201, "Odds": 1.9827,
			"BetMoney": 55, "TotalMoney": 55, "BetTime": "2020-01-01 10:00:00",
		}
		tc.mutate(item)
		raw, _ := json.Marshal(map[string]any{"Bets": []map[string]any{item}})
		_, payload := postImport(t, r, string(raw), "qa-token")
		rows := importResults(t, payload)
		if len(rows) != 1 || rows[0]["Outcome"] != "rejected" {
			t.Fatalf("%s: rows=%v", tc.name, rows)
		}
		if reason, _ := rows[0]["Reason"].(string); reason == "" || !bytes.Contains([]byte(reason), []byte(tc.want)) {
			t.Fatalf("%s: reason=%v want contains %q", tc.name, rows[0]["Reason"], tc.want)
		}
	}
	// 拒绝路径零副作用
	var betCount int64
	tx.Model(&Bet{}).Where("member_id IN (SELECT member_id FROM accounts WHERE account = ?)", memberName).Count(&betCount)
	if betCount != 0 {
		t.Fatalf("rejected bets leaked: %d rows", betCount)
	}
}

func TestMigrationImportAuth(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	r := setupMigrationHandler(t, tx)
	code, _ := postImport(t, r, `{"Bets":[{"SerialNo":1,"Account":"x","GameId":2001,"PeriodNo":"p","BetNo":201201,"Odds":2,"BetMoney":1,"TotalMoney":1,"BetTime":"2020-01-01 10:00:00"}]}`, "")
	if code != 401 {
		t.Fatalf("no token: code=%d want 401", code)
	}
	code, _ = postImport(t, r, `{"Bets":[{"SerialNo":1,"Account":"x","GameId":2001,"PeriodNo":"p","BetNo":201201,"Odds":2,"BetMoney":1,"TotalMoney":1,"BetTime":"2020-01-01 10:00:00"}]}`, "wrong")
	if code != 401 {
		t.Fatalf("bad token: code=%d want 401", code)
	}
}
