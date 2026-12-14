package bet

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

func TestBusinessOpenUsesShanghaiHours(t *testing.T) {
	for _, tc := range []struct {
		at   time.Time
		want bool
	}{
		{time.Date(2026, 1, 5, 19, 59, 0, 0, time.UTC), true}, // 上海次日 03:59
		{time.Date(2026, 1, 5, 20, 0, 0, 0, time.UTC), false}, // 上海次日 04:00
		{time.Date(2026, 1, 6, 0, 59, 0, 0, time.UTC), false}, // 上海 08:59
		{time.Date(2026, 1, 6, 1, 0, 0, 0, time.UTC), true},   // 上海 09:00
		{time.Date(2026, 1, 6, 15, 59, 0, 0, time.UTC), true}, // 上海 23:59
		{time.Date(2026, 1, 6, 16, 0, 0, 0, time.UTC), true},  // 上海次日 00:00
	} {
		if got := businessOpen(tc.at); got != tc.want {
			t.Errorf("businessOpen(%s)=%v want %v", tc.at, got, tc.want)
		}
	}
}

func TestBusinessDateUsesShanghaiBoundary(t *testing.T) {
	for _, tc := range []struct {
		at   time.Time
		want string
	}{
		{time.Date(2026, 1, 1, 19, 59, 0, 0, time.UTC), "2026-01-01"}, // 上海 1 月 2 日 03:59
		{time.Date(2026, 1, 1, 20, 0, 0, 0, time.UTC), "2026-01-02"},  // 上海 1 月 2 日 04:00
		{time.Date(2026, 1, 1, 21, 0, 0, 0, time.UTC), "2026-01-02"},
		{time.Date(2026, 1, 2, 3, 59, 0, 0, time.FixedZone("CST", 8*3600)), "2026-01-01"},
		{time.Date(2026, 1, 2, 4, 0, 0, 0, time.FixedZone("CST", 8*3600)), "2026-01-02"},
	} {
		if got := businessDate(tc.at); got != tc.want {
			t.Errorf("businessDate(%s)=%s want %s", tc.at, got, tc.want)
		}
	}
}

func TestLedgerTimeNameIncludesChineseWeekday(t *testing.T) {
	if got := ledgerTimeName("2026-12-09"); got != "2026-12-09 星期三" {
		t.Fatalf("ledgerTimeName=%q", got)
	}
}

func TestLedgerRowBetTimeUsesShanghai(t *testing.T) {
	row := ledgerRow(Bet{CreatedAt: time.Date(2026, 1, 1, 16, 30, 0, 0, time.UTC)})
	if row.BetTime != "2026-01-02 00:30:00" {
		t.Fatalf("BetTime=%s want Shanghai wall time", row.BetTime)
	}
}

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
		netProfit := decimal.RequireFromString(profit).Add(decimal.RequireFromString(water))
		resultMoney := decimal.Zero
		if settled == 1 {
			if decimal.RequireFromString(profit).IsPositive() {
				resultMoney = decimal.RequireFromString(total).Add(decimal.RequireFromString(profit))
			} else if decimal.RequireFromString(profit).IsZero() {
				resultMoney = decimal.RequireFromString(total)
			}
		}
		if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id,
			odds, bet_money, unit_count, total_money, water_rate, settle_status, result_status,
			result_money, profit_money, water_money, net_profit_money, created_at, updated_at)
			VALUES (?,2202,'qa-ledger',431000,4310,5.8,2,3,?,0.865,?,'赢',?,?,?,?,?,?)`,
			member, total, settled, resultMoney, profit, water, netProfit, created, created).Error; err != nil {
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
		day.WaterMoney.String() != "0.05" || day.ProfitMoney.String() != "5.65" {
		t.Fatalf("today aggregate=%+v", day)
	}
	prev := body.Data.Days[0]
	if prev.Date != businessDate(yesterday) || prev.BetCount != 1 || prev.BetMoney.String() != "4" ||
		prev.ProfitMoney.String() != "-3.97" {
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
		settled["ResultMoney"].(float64) != 5.6 || settled["ProfitMoney"].(float64) != 5.65 ||
		settled["WaterMoney"].(float64) != 0.05 {
		t.Fatalf("settled group=%+v", settled)
	}
	period := callPath("/api/internal/member/ledger/period?account=" + account.Account +
		"&date=" + todayText + "&settle_status=1")["Data"].(map[string]any)
	if period["RecordCount"].(float64) != 1 || period["TotalBetMoney"].(float64) != 6 ||
		period["TotalMemberProfitMoney"].(float64) != 5.65 {
		t.Fatalf("period summary=%+v", period)
	}
	detail := callPath("/api/internal/member/ledger/detail?account=" + account.Account +
		"&date=" + todayText + "&settle_status=1")["Data"].(map[string]any)
	list := detail["DataList"].([]any)
	if detail["RecordCount"].(float64) != 1 || len(list) != 3 {
		t.Fatalf("detail record=%v list=%d want 1 record and row+subtotal+total", detail["RecordCount"], len(list))
	}
	row := list[0].(map[string]any)
	if row["BetMoney"].(float64) != 6 || row["MemberProfitMoney"].(float64) != 5.65 ||
		row["MemberResultMoney"].(float64) != 5.6 || row["MemberWaterMoney"].(float64) != 0.05 ||
		row["GameId"].(float64) != 2202 || row["MemberWaterRate"].(float64) != 0.00865 {
		t.Fatalf("detail row=%+v", row)
	}
	t.Logf("drill summary=%v period=%v detail=%v", summary, period["RecordCount"], list[0])
}

func TestMemberLedgerOpenServesUnsettledAcrossDates(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	member := createBetTestAccount(t, tx, "100")
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", member).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	today := time.Now()
	yesterday := today.AddDate(0, 0, -2)
	insert := func(created time.Time, gameID int, total, waterRate string, settleStatus, betStatus int) uint64 {
		t.Helper()
		result := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id,
			odds, bet_money, unit_count, total_money, water_rate, bet_status, settle_status, result_status,
			result_money, profit_money, water_money, net_profit_money, created_at, updated_at)
			VALUES (?,?,'qa-open',431000,4310,5.8,2,1,?,?,?,?,'',0,0,0,0,?,?) RETURNING id`,
			member, gameID, total, waterRate, betStatus, settleStatus, created, created)
		if result.Error != nil {
			t.Fatal(result.Error)
		}
		var id uint64
		row := tx.Raw(`SELECT id FROM bets WHERE member_id = ? ORDER BY id DESC LIMIT 1`, member)
		if err := row.Scan(&id).Error; err != nil {
			t.Fatal(err)
		}
		return id
	}
	openYesterday := insert(yesterday, 2202, "4", "0.865", 0, 1)
	openToday := insert(today, 2001, "6", "0.865", 0, 1)
	insert(today, 2001, "8", "0.865", 1, 1)  // 已结算不出现
	insert(today, 2001, "9", "0.865", 0, 2)  // 已撤销/失败不出现在 open 视图

	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewMemberLedgerHandler(tx, "ledger-token").RegisterRoutes(router)
	call := func(path string) (int, map[string]any) {
		t.Helper()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("X-Admin-Token", "ledger-token")
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		var body map[string]any
		if rec.Code == http.StatusOK {
			if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
				t.Fatal(err)
			}
		}
		return rec.Code, body
	}

	code, body := call("/api/internal/member/ledger/open?account=" + account.Account)
	if code != http.StatusOK || body["Status"].(float64) != 1 {
		t.Fatalf("open status=%d body=%v", code, body)
	}
	data := body["Data"].(map[string]any)
	rows := data["Rows"].([]any)
	if len(rows) != 2 {
		t.Fatalf("open rows=%v want 2 (跨日期未结算)", rows)
	}
	// 最新在前
	first := rows[0].(map[string]any)
	second := rows[1].(map[string]any)
	if uint64(first["BetId"].(float64)) != openToday || uint64(second["BetId"].(float64)) != openYesterday {
		t.Fatalf("order newest-first broken: %v then %v", first["BetId"], second["BetId"])
	}
	if first["TotalMoney"].(float64) != 6 || first["MemberReturnWaterRate"].(float64) != 0.865 {
		t.Fatalf("row fields wrong: %+v", first)
	}

	// 游戏过滤
	_, body = call("/api/internal/member/ledger/open?account=" + account.Account + "&game_id=2202")
	rows = body["Data"].(map[string]any)["Rows"].([]any)
	if len(rows) != 1 || uint64(rows[0].(map[string]any)["BetId"].(float64)) != openYesterday {
		t.Fatalf("game filter rows=%v", rows)
	}

	// failed 视图：只有撤销/失败单
	_, body = call("/api/internal/member/ledger/open?account=" + account.Account + "&view=failed")
	rows = body["Data"].(map[string]any)["Rows"].([]any)
	if len(rows) != 1 {
		t.Fatalf("failed rows=%v want 1", rows)
	}

	// 未授权
	req := httptest.NewRequest(http.MethodGet, "/api/internal/member/ledger/open?account="+account.Account, nil)
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("missing token status=%d", rec.Code)
	}

	// 账号不存在
	_, body = call("/api/internal/member/ledger/open?account=nobody")
	if body["Status"].(float64) != 0 {
		t.Fatalf("unknown account should Status=0: %v", body)
	}

	heartbeat := "/api/internal/member/ledger/heartbeat?account=" + account.Account
	if status, _ := call(heartbeat); status != http.StatusBadRequest {
		t.Fatalf("missing game status=%d", status)
	}
	check := func(game string, total float64, amounts ...float64) {
		t.Helper()
		status, response := call(heartbeat + "&game_id=" + game)
		snapshot, ok := response["Data"].(map[string]any)
		if status != http.StatusOK || !ok || snapshot["Balance"] != float64(100) || snapshot["BetMoney"] != total {
			t.Fatalf("heartbeat game=%s status=%d response=%v", game, status, response)
		}
		recent, ok := snapshot["BetData"].([]any)
		if !ok || len(recent) != len(amounts) {
			t.Fatalf("recent=%v want %v", recent, amounts)
		}
		for i, amount := range amounts {
			if recent[i].(map[string]any)["BetMoney"] != amount {
				t.Fatalf("recent[%d]=%v want %v", i, recent[i], amount)
			}
		}
	}
	check("2002", 0)
	check("2202", 4, 4)
	check("2001", 6, 8, 6)
	for _, amount := range []string{"1", "2", "3", "4", "5"} {
		insert(today, 2001, amount, "0.865", 0, 1)
	}
	check("2001", 21, 5, 4, 3, 2, 1)
	if err := tx.Model(&Bet{}).Where("id = ?", openToday).Update("settle_status", 1).Error; err != nil {
		t.Fatal(err)
	}
	check("2001", 15, 5, 4, 3, 2, 1)
}
