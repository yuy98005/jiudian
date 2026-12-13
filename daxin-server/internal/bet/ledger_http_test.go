package bet

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
)

func TestMemberLedgerAggregatesByBusinessDay(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	member := createBetTestAccount(t, tx, "100")
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", member).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	today := time.Now()
	yesterday := today.AddDate(0, 0, -1)
	insert := func(created time.Time, total, water, profit string, settled int) {
		t.Helper()
		if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id,
			odds, bet_money, unit_count, total_money, water_rate, settle_status, result_status,
			result_money, profit_money, water_money, net_profit_money, created_at, updated_at)
			VALUES (?,2202,'qa-ledger',431000,4310,5.8,2,3,?,0.865,?,'赢',0,?,?,?,?,?)`,
			member, total, settled, profit, water, profit, created, created).Error; err != nil {
			t.Fatal(err)
		}
	}
	insert(today, "6", "0.05", "5.6", 1)
	insert(today, "2", "0", "0", 0)
	insert(yesterday, "4", "0.03", "-4", 1)

	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewMemberLedgerHandler(tx, "ledger-token").RegisterRoutes(router)
	call := func(token string) *httptest.ResponseRecorder {
		t.Helper()
		req := httptest.NewRequest(http.MethodGet, "/api/internal/member/ledger?account="+account.Account, nil)
		if token != "" {
			req.Header.Set("X-Admin-Token", token)
		}
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		return rec
	}
	if rec := call(""); rec.Code != http.StatusUnauthorized {
		t.Fatalf("missing token status=%d", rec.Code)
	}
	if rec := call("wrong"); rec.Code != http.StatusUnauthorized {
		t.Fatalf("wrong token status=%d", rec.Code)
	}
	rec := call("ledger-token")
	if rec.Code != http.StatusOK {
		t.Fatalf("ledger status=%d body=%s", rec.Code, rec.Body.String())
	}
	var body struct {
		Status int
		Data   ledgerSnapshot
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	if body.Status != 1 || body.Data.Balance.String() != "100" || body.Data.Account != account.Account {
		t.Fatalf("unexpected ledger: %+v", body)
	}
	if len(body.Data.Days) != 2 {
		t.Fatalf("days=%+v want today and yesterday", body.Data.Days)
	}
	day := body.Data.Days[1]
	if day.Date != businessDate(today) || day.BetCount != 2 || day.BetMoney.String() != "8" ||
		day.WaterMoney.String() != "0.05" || day.ProfitMoney.String() != "5.6" {
		t.Fatalf("today aggregate=%+v", day)
	}
	prev := body.Data.Days[0]
	if prev.Date != businessDate(yesterday) || prev.BetCount != 1 || prev.BetMoney.String() != "4" ||
		prev.ProfitMoney.String() != "-4" {
		t.Fatalf("yesterday aggregate=%+v", prev)
	}
	t.Logf("ledger days=%+v balance=%s", body.Data.Days, body.Data.Balance)

	callPath := func(path string) map[string]any {
		t.Helper()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("X-Admin-Token", "ledger-token")
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("%s status=%d body=%s", path, rec.Code, rec.Body.String())
		}
		var payload map[string]any
		if err := json.Unmarshal(rec.Body.Bytes(), &payload); err != nil {
			t.Fatal(err)
		}
		return payload
	}
	todayText := businessDate(today)
	summary := callPath("/api/internal/member/ledger/date?account=" + account.Account + "&date=" + todayText)["Data"].([]any)
	if len(summary) != 2 {
		t.Fatalf("date summary groups=%+v want settled and unsettled", summary)
	}
	settled := summary[0].(map[string]any)
	if settled["SettleStatus"].(float64) != 1 || settled["BetMoney"].(float64) != 6 ||
		settled["ProfitMoney"].(float64) != 5.6 || settled["WaterMoney"].(float64) != 0.05 {
		t.Fatalf("settled group=%+v", settled)
	}
	period := callPath("/api/internal/member/ledger/period?account=" + account.Account +
		"&date=" + todayText + "&settle_status=1")["Data"].(map[string]any)
	if period["RecordCount"].(float64) != 1 || period["TotalBetMoney"].(float64) != 6 ||
		period["TotalMemberProfitMoney"].(float64) != 5.6 {
		t.Fatalf("period summary=%+v", period)
	}
	detail := callPath("/api/internal/member/ledger/detail?account=" + account.Account +
		"&date=" + todayText + "&settle_status=1")["Data"].(map[string]any)
	list := detail["DataList"].([]any)
	if detail["RecordCount"].(float64) != 1 || len(list) != 3 {
		t.Fatalf("detail record=%v list=%d want 1 record and row+subtotal+total", detail["RecordCount"], len(list))
	}
	row := list[0].(map[string]any)
	if row["BetMoney"].(float64) != 6 || row["MemberProfitMoney"].(float64) != 5.6 || row["GameId"].(float64) != 2202 {
		t.Fatalf("detail row=%+v", row)
	}
	t.Logf("drill summary=%v period=%v detail=%v", summary, period["RecordCount"], list[0])
}
