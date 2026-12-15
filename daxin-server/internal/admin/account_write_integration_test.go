package admin

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"

	"daxin-server/internal/auth"
	"daxin-server/internal/bet"
	"daxin-server/internal/config"
	"daxin-server/internal/draw"
	"daxin-server/internal/report"
	"daxin-server/internal/store"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
	"github.com/shopspring/decimal"
	"golang.org/x/crypto/bcrypt"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func accountWriteIntegrationDB(t *testing.T) *gorm.DB {
	t.Helper()
	if os.Getenv("DAXIN_RUN_DB_TESTS") != "1" {
		t.Skip("set DAXIN_RUN_DB_TESTS=1 to run PostgreSQL integration test")
	}
	cfg := config.Load()
	db, err := gorm.Open(postgres.Open(cfg.DatabaseURL), &gorm.Config{})
	if err != nil {
		t.Skipf("PostgreSQL unavailable: %v", err)
	}
	return db
}

const awAdminToken = "aw-test-admin-token"
const awJWTSecret = "aw-test-jwt-secret"

func newAccountWriteTestRouter(t *testing.T, tx *gorm.DB) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)
	r := gin.New()
	authHandler := auth.NewHandler(nil, awJWTSecret)
	NewAccountWriteHandler(tx, awAdminToken, authHandler).RegisterRoutes(r)
	return r
}

func awPost(t *testing.T, r *gin.Engine, path string, payload any, headers map[string]string) (int, map[string]any) {
	t.Helper()
	raw, err := json.Marshal(payload)
	if err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest(http.MethodPost, path, bytes.NewReader(raw))
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)
	var out map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
		t.Fatalf("response not json: %s", rec.Body.String())
	}
	return rec.Code, out
}

func awHeaders() map[string]string { return map[string]string{"X-Admin-Token": awAdminToken} }

func TestAccountNextDayCreditConfiguration(t *testing.T) {
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	router := newAccountWriteTestRouter(t, tx)
	const readPath, updatePath = "/api/manage/account/credit-setting", "/api/manage/account/update"
	parent := awInsertAccount(t, tx, "aw-nextday-parent", 2, 0, 0, 1, "500", "500", "0")
	child := awInsertAccount(t, tx, "aw-nextday-child", 11, parent, 2, 1, "80", "100", "0")
	cash := awInsertAccount(t, tx, "aw-nextday-cash", 11, parent, 2, 2, "37", "0", "0")
	outsider := awInsertAccount(t, tx, "aw-nextday-outsider", 2, 0, 0, 1, "500", "500", "0")
	check := func(enabled bool, amount any) {
		t.Helper()
		code, res := awPost(t, router, readPath, map[string]any{"memberId": child}, awHeaders())
		data, _ := res["Data"].(map[string]any)
		if code != 200 || data["nextDayEnabled"] != enabled || data["nextDayAmount"] != amount {
			t.Fatalf("readback code=%d: %v", code, res)
		}
	}
	check(false, nil)
	code, _ := awPost(t, router, updatePath, map[string]any{
		"memberId": child, "credit": 100, "nextDayEnabled": true, "nextDayAmount": 60,
	}, awHeaders())
	if code != 200 {
		t.Fatal("could not stage next-day credit")
	}
	check(true, float64(60))
	for _, payload := range []map[string]any{
		{"memberId": child, "nextDayEnabled": true, "nextDayAmount": 100},
		{"memberId": child, "nextDayEnabled": true, "nextDayAmount": 19},
		{"memberId": child, "nextDayEnabled": true, "nextDayAmount": 30.5},
		{"memberId": cash, "nextDayEnabled": true, "nextDayAmount": 0},
		{"memberId": child, "nextDayEnabled": false, "holds": []map[string]any{{"gameId": 999999}}},
	} {
		if code, _ := awPost(t, router, updatePath, payload, awHeaders()); code != 400 {
			t.Fatalf("expected transactional rejection, got %d", code)
		}
	}
	check(true, float64(60))
	if code, _ := awPost(t, router, readPath, map[string]any{"memberId": child},
		map[string]string{"Authorization": "Bearer " + awMintToken(t, outsider)}); code != 403 {
		t.Fatalf("cross-branch read status = %d", code)
	}
	if code, _ := awPost(t, router, updatePath, map[string]any{"memberId": child, "nextDayEnabled": false}, awHeaders()); code != 200 {
		t.Fatal("could not cancel next-day credit")
	}
	check(false, nil)
	for id, want := range map[int64][2]string{child: {"100", "80"}, cash: {"0", "37"}, parent: {"500", "500"}} {
		a := awReadAccount(t, tx, id)
		if a.Credit.String() != want[0] || a.Balance.String() != want[1] || len(awBalanceLogs(t, tx, id)) != 0 {
			t.Fatalf("configuration affected current credit or balances for fixture %d", id)
		}
	}
}

func awMintToken(t *testing.T, memberID int64) string {
	t.Helper()
	claims := jwt.MapClaims{"mid": memberID, "typ": "access", "iss": "daxin-server",
		"iat": time.Now().Unix(), "exp": time.Now().Add(time.Hour).Unix()}
	token, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString([]byte(awJWTSecret))
	if err != nil {
		t.Fatal(err)
	}
	return token
}

type awAccountRow struct {
	MemberID      int64           `gorm:"column:member_id"`
	Account       string          `gorm:"column:account"`
	PasswordHash  string          `gorm:"column:password_hash"`
	Nickname      string          `gorm:"column:nickname"`
	Memo          string          `gorm:"column:memo"`
	ParentID      int64           `gorm:"column:parent_id"`
	ParentLevel   int             `gorm:"column:parent_level"`
	MemberLevel   int             `gorm:"column:member_level"`
	MoneyType     int16           `gorm:"column:money_type"`
	Balance       decimal.Decimal `gorm:"column:balance"`
	Credit        decimal.Decimal `gorm:"column:credit"`
	TotalHoldRate decimal.Decimal `gorm:"column:total_hold_rate"`
	IsDisabled    bool            `gorm:"column:is_disabled"`
	IsLocked      bool            `gorm:"column:is_locked"`
	IsPaused      bool            `gorm:"column:is_paused"`
	IsMultipleBet bool            `gorm:"column:is_multiple_bet"`
	OverLevelSave bool            `gorm:"column:over_level_save_draw"`
	HandicapID    int             `gorm:"column:handicap_id"`
}

func (awAccountRow) TableName() string { return "accounts" }

func awInsertAccount(t *testing.T, tx *gorm.DB, account string, level int, parentID int64, parentLevel int, moneyType int, balance, credit, hold string) int64 {
	t.Helper()
	var id int64
	err := tx.Raw(`INSERT INTO accounts (account,nickname,parent_id,parent_level,member_level,money_type,balance,credit,total_hold_rate,handicap_id)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1) RETURNING member_id`,
		account, account, parentID, parentLevel, level, moneyType, balance, credit, hold).Scan(&id).Error
	if err != nil {
		t.Fatalf("insert account %s: %v", account, err)
	}
	return id
}

func awReadAccount(t *testing.T, tx *gorm.DB, memberID int64) awAccountRow {
	t.Helper()
	var row awAccountRow
	if err := tx.Where("member_id = ?", memberID).First(&row).Error; err != nil {
		t.Fatal(err)
	}
	return row
}

func awBalanceLogs(t *testing.T, tx *gorm.DB, memberID int64) []struct {
	ChangeType   string          `gorm:"column:change_type"`
	Amount       decimal.Decimal `gorm:"column:amount"`
	BalanceAfter decimal.Decimal `gorm:"column:balance_after"`
} {
	t.Helper()
	var rows []struct {
		ChangeType   string          `gorm:"column:change_type"`
		Amount       decimal.Decimal `gorm:"column:amount"`
		BalanceAfter decimal.Decimal `gorm:"column:balance_after"`
	}
	if err := tx.Table("balance_logs").Select("change_type,amount,balance_after").Where("member_id = ?", memberID).Order("id").Find(&rows).Error; err != nil {
		t.Fatal(err)
	}
	return rows
}

func TestAccountWriteCreateUpdateCreditLifecycle(t *testing.T) {
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	router := newAccountWriteTestRouter(t, tx)
	suffix := time.Now().UnixNano() % 100000000
	parentName := fmt.Sprintf("awp%d", suffix)
	parentID := awInsertAccount(t, tx, parentName, 2, 0, 0, 1, "500", "500", "90")

	createPayload := map[string]any{
		"account":        fmt.Sprintf("awc%d", suffix),
		"password":       "Aa123456",
		"nickname":       "写穿代理",
		"memo":           "隔离创建",
		"parentMemberId": parentID + 1000000, // 模拟 sim 旧 ID；必须按 parentAccount 兜底
		"parentAccount":  parentName,
		"memberLevel":    3,
		"moneyType":      1,
		"credit":         decimal.RequireFromString("100"),
		"totalHoldRate":  decimal.RequireFromString("30"),
		"handicapId":     1,
		"isMultipleBet":  true,
		"holds":          []map[string]any{{"gameId": 2001, "parentHoldRate": 5, "interceptHoldRate": 0, "isInterceptHold": false}},
		"actor":          "aw-test",
	}
	code, resp := awPost(t, router, "/api/manage/account/create", createPayload, awHeaders())
	if code != http.StatusOK || resp["Status"].(float64) != 1 {
		t.Fatalf("create failed code=%d resp=%v", code, resp)
	}
	data := resp["Data"].(map[string]any)
	createdID := int64(data["memberId"].(float64))
	if createdID == 0 || createdID == parentID+1000000 {
		t.Fatalf("unexpected created id %d", createdID)
	}
	row := awReadAccount(t, tx, createdID)
	if row.Account != createPayload["account"] || row.ParentID != parentID || row.ParentLevel != 2 || row.MemberLevel != 3 {
		t.Fatalf("created hierarchy wrong: %+v", row)
	}
	if !row.Balance.Equal(decimal.RequireFromString("100")) || !row.Credit.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("created wallet wrong: %+v", row)
	}
	if !row.IsMultipleBet || row.IsDisabled || row.IsLocked || row.IsPaused {
		t.Fatalf("created flags wrong: %+v", row)
	}
	if err := bcrypt.CompareHashAndPassword([]byte(row.PasswordHash), []byte("Aa123456")); err != nil {
		t.Fatalf("password hash does not verify: %v", err)
	}
	logs := awBalanceLogs(t, tx, createdID)
	if len(logs) != 1 || logs[0].ChangeType != "account_opening" || !logs[0].Amount.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("opening ledger wrong: %+v", logs)
	}
	parentRow := awReadAccount(t, tx, parentID)
	if !parentRow.Balance.Equal(decimal.RequireFromString("400")) {
		t.Fatalf("create must move opening credit out of parent balance: %+v", parentRow)
	}
	parentLogs := awBalanceLogs(t, tx, parentID)
	if len(parentLogs) != 1 || parentLogs[0].ChangeType != "credit_assign" || !parentLogs[0].Amount.Equal(decimal.RequireFromString("-100")) {
		t.Fatalf("parent opening assignment ledger wrong: %+v", parentLogs)
	}
	var holdLine int64
	tx.Table("account_hold_line").Where("member_id = ? AND balance_group = 1 AND total_hold_rate = 30", createdID).Count(&holdLine)
	if holdLine != 1 {
		t.Fatalf("account_hold_line missing for created agent")
	}
	var parentHold int64
	tx.Table("account_parent_hold").Where("child_member_id = ? AND game_id = 2001 AND parent_hold_rate = 5", createdID).Count(&parentHold)
	if parentHold != 1 {
		t.Fatalf("account_parent_hold missing for created child")
	}

	updatePayload := map[string]any{
		"memberId": createdID + 1000000,
		"account":  row.Account,
		"nickname": "写穿代理改",
		"memo":     "隔离修改",
		"credit":   decimal.RequireFromString("150"),
		"holds":    []map[string]any{{"gameId": 2002, "parentHoldRate": 7, "interceptHoldRate": 0, "isInterceptHold": false}},
	}
	code, resp = awPost(t, router, "/api/manage/account/update", updatePayload, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("credit increase failed code=%d resp=%v", code, resp)
	}
	row = awReadAccount(t, tx, createdID)
	if row.Nickname != "写穿代理改" || row.Memo != "隔离修改" || !row.Credit.Equal(decimal.RequireFromString("150")) || !row.Balance.Equal(decimal.RequireFromString("150")) {
		t.Fatalf("credit increase row wrong: %+v", row)
	}
	updatePayload["credit"] = decimal.RequireFromString("120")
	delete(updatePayload, "holds")
	code, resp = awPost(t, router, "/api/manage/account/update", updatePayload, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("credit decrease failed code=%d resp=%v", code, resp)
	}
	row = awReadAccount(t, tx, createdID)
	if !row.Credit.Equal(decimal.RequireFromString("120")) || !row.Balance.Equal(decimal.RequireFromString("120")) {
		t.Fatalf("credit decrease row wrong: %+v", row)
	}
	logs = awBalanceLogs(t, tx, createdID)
	if len(logs) != 3 || logs[1].ChangeType != "credit_adjust" || !logs[1].Amount.Equal(decimal.RequireFromString("50")) ||
		logs[2].ChangeType != "credit_adjust" || !logs[2].Amount.Equal(decimal.RequireFromString("-30")) {
		t.Fatalf("credit adjustment ledger wrong: %+v", logs)
	}
	parentRow = awReadAccount(t, tx, parentID)
	if !parentRow.Balance.Equal(decimal.RequireFromString("380")) {
		t.Fatalf("credit adjustments must move parent balance oppositely: %+v", parentRow)
	}
	var hold2002 int64
	tx.Table("account_parent_hold").Where("child_member_id = ? AND game_id = 2002 AND parent_hold_rate = 7", createdID).Count(&hold2002)
	if hold2002 != 1 {
		t.Fatalf("update must atomically write parent hold rows")
	}
	parentLogs = awBalanceLogs(t, tx, parentID)
	if len(parentLogs) != 3 || !parentLogs[1].Amount.Equal(decimal.RequireFromString("-50")) || !parentLogs[2].Amount.Equal(decimal.RequireFromString("30")) {
		t.Fatalf("parent adjustment ledger wrong: %+v", parentLogs)
	}

	statusPayload := map[string]any{"memberId": createdID, "isPaused": true, "isLocked": true}
	code, resp = awPost(t, router, "/api/manage/account/status", statusPayload, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("status update failed code=%d resp=%v", code, resp)
	}
	row = awReadAccount(t, tx, createdID)
	if !row.IsPaused || !row.IsLocked || row.IsDisabled {
		t.Fatalf("status row wrong: %+v", row)
	}

	// 现金模式：编辑基本额度不改变钱包余额（对齐当前 sim 契约；存取款另行取证）。
	memberPayload := map[string]any{
		"account": fmt.Sprintf("awm%d", suffix), "parentMemberId": createdID, "memberLevel": 11,
		"moneyType": 2, "credit": decimal.RequireFromString("80"), "password": "Aa123456", "actor": "aw-test",
	}
	code, resp = awPost(t, router, "/api/manage/account/create", memberPayload, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("cash member create failed code=%d resp=%v", code, resp)
	}
	memberID := int64(resp["Data"].(map[string]any)["memberId"].(float64))
	code, resp = awPost(t, router, "/api/manage/account/update", map[string]any{
		"memberId": memberID, "credit": decimal.RequireFromString("95"),
	}, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("cash credit update failed code=%d resp=%v", code, resp)
	}
	memberRow := awReadAccount(t, tx, memberID)
	if !memberRow.Credit.Equal(decimal.RequireFromString("95")) || !memberRow.Balance.Equal(decimal.RequireFromString("80")) {
		t.Fatalf("cash credit update must not move wallet: %+v", memberRow)
	}
	agentAfterCashCreate := awReadAccount(t, tx, createdID)
	if !agentAfterCashCreate.Balance.Equal(decimal.RequireFromString("40")) {
		t.Fatalf("cash opening amount must come out of parent wallet once: %+v", agentAfterCashCreate)
	}

	creditChildPayload := map[string]any{
		"account": fmt.Sprintf("awc2%d", suffix), "password": "Aa123456", "parentMemberId": createdID,
		"memberLevel": 11, "moneyType": 1, "credit": decimal.RequireFromString("20"),
	}
	code, resp = awPost(t, router, "/api/manage/account/create", creditChildPayload, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("credit child create failed code=%d resp=%v", code, resp)
	}
	code, resp = awPost(t, router, "/api/manage/account/update", map[string]any{
		"memberId": createdID, "credit": decimal.RequireFromString("100"),
	}, awHeaders())
	if code == http.StatusOK {
		t.Fatalf("credit below direct child allocations must reject: %v", resp)
	}

	// 重复账号/别名、越权代理都必须拒绝。
	code, resp = awPost(t, router, "/api/manage/account/create", createPayload, awHeaders())
	if code == http.StatusOK {
		t.Fatalf("duplicate account must reject: %v", resp)
	}
	beforeParent := awReadAccount(t, tx, parentID)
	beforeParentLogs := awBalanceLogs(t, tx, parentID)
	tooMuch := map[string]any{
		"account": fmt.Sprintf("awl%d", suffix), "password": "Aa123456", "parentMemberId": parentID,
		"memberLevel": 3, "moneyType": 1, "credit": decimal.RequireFromString("5000"),
	}
	code, resp = awPost(t, router, "/api/manage/account/create", tooMuch, awHeaders())
	if code == http.StatusOK {
		t.Fatalf("over-allocation must reject: %v", resp)
	}
	if after := awReadAccount(t, tx, parentID); !after.Balance.Equal(beforeParent.Balance) {
		t.Fatalf("rejected over-allocation moved parent balance: before=%+v after=%+v", beforeParent, after)
	}
	if afterLogs := awBalanceLogs(t, tx, parentID); len(afterLogs) != len(beforeParentLogs) {
		t.Fatalf("rejected over-allocation wrote parent ledger: %+v", afterLogs)
	}
	conflictUpdate := map[string]any{"memberId": createdID, "account": parentName, "nickname": "冲突"}
	code, resp = awPost(t, router, "/api/manage/account/update", conflictUpdate, awHeaders())
	if code == http.StatusOK {
		t.Fatalf("conflicting account reference must reject: %v", resp)
	}
	otherID := awInsertAccount(t, tx, fmt.Sprintf("awo%d", suffix), 2, 0, 0, 1, "0", "0", "0")
	bearer := map[string]string{"Authorization": "Bearer " + awMintToken(t, otherID)}
	badCreate := map[string]any{
		"account": fmt.Sprintf("awx%d", suffix), "parentMemberId": createdID, "memberLevel": 11,
		"moneyType": 1, "credit": decimal.Zero, "password": "Aa123456",
	}
	code, resp = awPost(t, router, "/api/manage/account/create", badCreate, bearer)
	if code != http.StatusForbidden {
		t.Fatalf("off-tree create should be 403, code=%d resp=%v", code, resp)
	}
	bearer = map[string]string{"Authorization": "Bearer " + awMintToken(t, createdID)}
	goodCreate := map[string]any{
		"account": fmt.Sprintf("awx%d", suffix), "parentMemberId": createdID, "memberLevel": 11,
		"moneyType": 1, "credit": decimal.Zero, "password": "Aa123456",
	}
	code, resp = awPost(t, router, "/api/manage/account/create", goodCreate, bearer)
	if code != http.StatusOK {
		t.Fatalf("direct parent create should pass, code=%d resp=%v", code, resp)
	}
	t.Logf("create/update/status lifecycle: opening ledger, credit adjustments, cash separation, duplicate and scope checks verified")
}

type awDrawProvider struct {
	period *draw.Period
	result *draw.Result
}

func (p *awDrawProvider) CurrentPeriod(context.Context, int) (*draw.Period, error) {
	return p.period, nil
}

func (p *awDrawProvider) Result(context.Context, int, string) (*draw.Result, error) {
	return p.result, nil
}

func awCreateAccount(t *testing.T, router *gin.Engine, payload map[string]any) int64 {
	t.Helper()
	code, resp := awPost(t, router, "/api/manage/account/create", payload, awHeaders())
	if code != http.StatusOK || resp["Status"].(float64) != 1 {
		t.Fatalf("account create failed code=%d resp=%v payload=%v", code, resp, payload)
	}
	data := resp["Data"].(map[string]any)
	return int64(data["memberId"].(float64))
}

func TestAccountWriteToBetSettlementResetReportLifecycle(t *testing.T) {
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	router := newAccountWriteTestRouter(t, tx)
	suffix := time.Now().UnixNano() % 100000000

	lv1ID := awCreateAccount(t, router, map[string]any{
		"account": fmt.Sprintf("awl1%d", suffix), "password": "Aa123456", "memberLevel": 2,
		"moneyType": 1, "credit": decimal.RequireFromString("1000"), "totalHoldRate": decimal.RequireFromString("90"),
	})
	agentID := awCreateAccount(t, router, map[string]any{
		"account": fmt.Sprintf("awa%d", suffix), "password": "Aa123456", "parentMemberId": lv1ID,
		"memberLevel": 3, "moneyType": 1, "credit": decimal.RequireFromString("500"), "totalHoldRate": decimal.RequireFromString("50"),
		"holds": []map[string]any{{"gameId": 2001, "parentHoldRate": 20}},
	})
	memberID := awCreateAccount(t, router, map[string]any{
		"account": fmt.Sprintf("awm%d", suffix), "password": "Aa123456", "parentMemberId": agentID,
		"memberLevel": 11, "moneyType": 1, "credit": decimal.RequireFromString("100"),
		"holds": []map[string]any{{"gameId": 2001, "parentHoldRate": 50}},
	})
	for id, want := range map[int64]string{lv1ID: "500", agentID: "400", memberID: "100"} {
		if row := awReadAccount(t, tx, id); !row.Balance.Equal(decimal.RequireFromString(want)) {
			t.Fatalf("post-create account %d balance=%s want %s", id, row.Balance, want)
		}
	}

	periodNo := "20270105001"
	drawTS, err := draw.PeriodDrawUnix(2001, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	provider := &awDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawTS, 0)},
	}
	odds, err := bet.LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	betSvc := bet.NewService(tx, odds, provider)
	fixedNow := time.Date(2027, 1, 5, 10, 0, 0, 0, time.UTC)
	betSvc.SetClock(func() time.Time { return fixedNow })
	bet.NewMemberLedgerHandler(tx, awAdminToken).RegisterRoutes(router)
	read := func(view, extra string) map[string]any {
		t.Helper()
		path := fmt.Sprintf("/api/internal/member/ledger/%s?account=awm%d&game_id=2001%s", view, suffix, extra)
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("X-Admin-Token", awAdminToken)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		var response struct {
			Status int
			Data   map[string]any
		}
		if err := json.Unmarshal(rec.Body.Bytes(), &response); err != nil || response.Status != 1 {
			t.Fatalf("%s status=%d err=%v", view, response.Status, err)
		}
		return response.Data
	}
	checkHeartbeat := func(balance, open float64, count int) {
		t.Helper()
		data := read("heartbeat", "")
		recent, ok := data["BetData"].([]any)
		if !ok || len(recent) != count || data["Balance"] != balance || data["BetMoney"] != open {
			t.Fatalf("unexpected heartbeat: %v", data)
		}
		if count > 0 && recent[0].(map[string]any)["BetMoney"] != float64(2) {
			t.Fatalf("recent amount mismatch: %v", recent)
		}
	}
	checkHeartbeat(100, 0, 0)
	quote, err := betSvc.Quote(context.Background(), 2001, 201201, 1)
	if err != nil || quote == nil || quote.Data == nil || !quote.Data.Acceptable || quote.Data.PeriodNo != periodNo ||
		!quote.Data.Odds.Equal(decimal.RequireFromString("1.9827")) {
		t.Fatalf("quote mismatch: %+v err=%v", quote, err)
	}
	outcome, err := betSvc.Place(context.Background(), memberID, bet.PlaceRequest{
		GameID: 2001, PeriodNo: quote.Data.PeriodNo,
		BetItems: []bet.PlaceItem{{BetNo: 201201, Odds: quote.Data.Odds, BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("place through account-write-created member failed: outcome=%+v err=%v", outcome, err)
	}
	betID := outcome.Data.BetItems[0].BetID
	checkHeartbeat(98, 2, 1)
	openRows := read("open", "")["Rows"].([]any)
	if len(openRows) != 1 || openRows[0].(map[string]any)["BetId"] != float64(betID) {
		t.Fatalf("open rows mismatch: %v", openRows)
	}
	if row := awReadAccount(t, tx, memberID); !row.Balance.Equal(decimal.RequireFromString("98")) {
		t.Fatalf("post-bet member balance=%s want 98", row.Balance)
	}
	var shareCount int64
	if err := tx.Table("bet_shares").Where("bet_id = ?", betID).Count(&shareCount).Error; err != nil || shareCount != 4 {
		t.Fatalf("bet share count=%d err=%v want 4", shareCount, err)
	}

	settlement := bet.NewSettlementService(tx, provider, nil)
	settlement.SetClock(func() time.Time { return fixedNow })
	settled, err := settlement.SettleDue(context.Background())
	if err != nil || settled != 1 {
		t.Fatalf("settled=%d err=%v want 1", settled, err)
	}
	if row := awReadAccount(t, tx, memberID); !row.Balance.Equal(decimal.RequireFromString("101.9827")) {
		t.Fatalf("post-settle member balance=%s want 101.9827", row.Balance)
	}
	checkHeartbeat(101.9827, 0, 1)
	if count := read("open", "")["RecordCount"]; count != float64(0) {
		t.Fatalf("settled order still open: %v", count)
	}
	history := read("detail", "&date=2027-01-05&period="+periodNo)
	if history["RecordCount"] != float64(1) || history["DataList"].([]any)[0].(map[string]any)["BetId"] != float64(betID) {
		t.Fatalf("settled history mismatch: %v", history)
	}

	reportSvc := report.NewService(tx)
	viewer, err := reportSvc.Account(context.Background(), lv1ID)
	if err != nil {
		t.Fatal(err)
	}
	detail, err := reportSvc.BetDetail(context.Background(), viewer, report.Query{
		StartDate: "2027-01-05", EndDate: "2027-01-05", SettleStatus: 1,
		GameIDs: []int{2001}, ParentID: memberID, ChildType: report.ChildTypeMemberBet,
	})
	if err != nil || detail.RecordCount != 1 || len(detail.DataList) == 0 {
		t.Fatalf("report detail missing production bet: data=%+v err=%v", detail, err)
	}
	got := detail.DataList[0]
	if got.BetId != int64(betID) || !decimal.Decimal(got.BetMoney).Equal(decimal.RequireFromString("2")) ||
		!decimal.Decimal(got.MemberResultMoney).Equal(decimal.RequireFromString("1.9654")) ||
		!decimal.Decimal(got.MemberWaterMoney).Equal(decimal.RequireFromString("0.0173")) ||
		!decimal.Decimal(got.MemberProfitMoney).Equal(decimal.RequireFromString("1.9827")) {
		t.Fatalf("report money mismatch: %+v", got)
	}

	anchor := time.Date(2027, 1, 5, 0, 0, 0, 0, time.UTC)
	if err := tx.Exec(`UPDATE accounts SET credit_reset_day = ? WHERE member_id IN ?`, anchor, []int64{lv1ID, agentID, memberID}).Error; err != nil {
		t.Fatal(err)
	}
	resetter := store.NewCreditResetter(tx)
	resetter.SetClock(func() time.Time { return time.Date(2027, 1, 6, 0, 1, 0, 0, time.UTC) })
	count, err := resetter.ResetDue(context.Background())
	if err != nil || count < 3 {
		t.Fatalf("credit reset count=%d err=%v want at least 3", count, err)
	}
	for id, want := range map[int64]string{lv1ID: "500", agentID: "400", memberID: "100"} {
		if row := awReadAccount(t, tx, id); !row.Balance.Equal(decimal.RequireFromString(want)) {
			t.Fatalf("post-reset account %d balance=%s want allocation-aware %s", id, row.Balance, want)
		}
	}
	logs := awBalanceLogs(t, tx, memberID)
	if len(logs) != 5 {
		t.Fatalf("member ledger len=%d want opening,bet,payout,water,reset: %+v", len(logs), logs)
	}
	wantTypes := []string{"account_opening", "bet", "payout", "water", "credit_daily_reset"}
	wantAmounts := []string{"100", "-2", "3.9654", "0.0173", "-1.9827"}
	running := decimal.Zero
	for i, entry := range logs {
		if entry.ChangeType != wantTypes[i] || !entry.Amount.Equal(decimal.RequireFromString(wantAmounts[i])) {
			t.Fatalf("member ledger entry %d mismatch: %+v", i, entry)
		}
		running = running.Add(entry.Amount)
		if !entry.BalanceAfter.Equal(running) {
			t.Fatalf("member ledger running balance break at %d: %+v running=%s", i, entry, running)
		}
	}
	if !running.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("member ledger final running=%s want 100", running)
	}
	t.Logf("account-write tree member=%d bet=%d report/ledger/reset reconciled", memberID, betID)
}

func TestMigratedAccountTreeLifecycleRehearsal(t *testing.T) {
	if os.Getenv("DAXIN_MIGRATION_REHEARSAL") != "1" {
		t.Skip("set DAXIN_MIGRATION_REHEARSAL=1 against an isolated migration rehearsal database")
	}
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	idByAccount := map[string]int64{}
	for _, account := range []string{"migroot", "migagent", "migmember"} {
		var id int64
		if err := tx.Table("accounts").Where("account = ?", account).Pluck("member_id", &id).Error; err != nil || id == 0 {
			t.Fatalf("rehearsal account %s missing id=%d err=%v", account, id, err)
		}
		idByAccount[account] = id
	}
	lv1ID, agentID, memberID := idByAccount["migroot"], idByAccount["migagent"], idByAccount["migmember"]
	if agentID == lv1ID || memberID == agentID {
		t.Fatalf("rehearsal ids did not remap independently: %v", idByAccount)
	}
	for id, want := range map[int64]string{lv1ID: "500", agentID: "400", memberID: "100"} {
		if row := awReadAccount(t, tx, id); !row.Balance.Equal(decimal.RequireFromString(want)) {
			t.Fatalf("migrated account %d balance=%s want %s", id, row.Balance, want)
		}
	}
	var holdCount, waterCount, limitCount int64
	tx.Table("account_parent_hold").Where("child_member_id IN ?", []int64{agentID, memberID}).Count(&holdCount)
	tx.Table("account_water").Where("member_id IN ?", []int64{lv1ID, agentID, memberID}).Count(&waterCount)
	tx.Table("account_bet_limit").Where("member_id IN ?", []int64{lv1ID, agentID, memberID}).Count(&limitCount)
	if holdCount != 2 || waterCount != 3 || limitCount != 3 {
		t.Fatalf("migrated config counts hold/water/limit=%d/%d/%d", holdCount, waterCount, limitCount)
	}

	periodNo := "20270105001"
	drawTS, err := draw.PeriodDrawUnix(2001, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	provider := &awDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawTS, 0)},
	}
	odds, err := bet.LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	betSvc := bet.NewService(tx, odds, provider)
	fixedNow := time.Date(2027, 1, 5, 10, 0, 0, 0, time.UTC)
	betSvc.SetClock(func() time.Time { return fixedNow })
	outcome, err := betSvc.Place(context.Background(), memberID, bet.PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []bet.PlaceItem{{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")}},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].Status != 1 {
		t.Fatalf("migrated member place failed: outcome=%+v err=%v", outcome, err)
	}
	betID := outcome.Data.BetItems[0].BetID
	var shareCount int64
	tx.Table("bet_shares").Where("bet_id = ?", betID).Count(&shareCount)
	if shareCount != 4 {
		t.Fatalf("migrated bet share count=%d want 4", shareCount)
	}
	settlement := bet.NewSettlementService(tx, provider, nil)
	settlement.SetClock(func() time.Time { return fixedNow })
	settled, err := settlement.SettleDue(context.Background())
	if err != nil || settled != 1 {
		t.Fatalf("migrated bet settled=%d err=%v want 1", settled, err)
	}
	if row := awReadAccount(t, tx, memberID); !row.Balance.Equal(decimal.RequireFromString("101.9827")) {
		t.Fatalf("migrated post-settle balance=%s want 101.9827", row.Balance)
	}
	reportSvc := report.NewService(tx)
	viewer, err := reportSvc.Account(context.Background(), lv1ID)
	if err != nil {
		t.Fatal(err)
	}
	detail, err := reportSvc.BetDetail(context.Background(), viewer, report.Query{
		StartDate: "2027-01-05", EndDate: "2027-01-05", SettleStatus: 1,
		GameIDs: []int{2001}, ParentID: memberID, ChildType: report.ChildTypeMemberBet,
	})
	if err != nil || detail.RecordCount != 1 || len(detail.DataList) == 0 {
		t.Fatalf("migrated report detail missing: data=%+v err=%v", detail, err)
	}
	got := detail.DataList[0]
	if got.BetId != int64(betID) || !decimal.Decimal(got.MemberResultMoney).Equal(decimal.RequireFromString("1.9654")) ||
		!decimal.Decimal(got.MemberWaterMoney).Equal(decimal.RequireFromString("0.0173")) ||
		!decimal.Decimal(got.MemberProfitMoney).Equal(decimal.RequireFromString("1.9827")) {
		t.Fatalf("migrated report money mismatch: %+v", got)
	}

	anchor := time.Date(2027, 1, 5, 0, 0, 0, 0, time.UTC)
	if err := tx.Exec(`UPDATE accounts SET credit_reset_day = ? WHERE member_id IN ?`, anchor, []int64{lv1ID, agentID, memberID}).Error; err != nil {
		t.Fatal(err)
	}
	resetter := store.NewCreditResetter(tx)
	resetter.SetClock(func() time.Time { return time.Date(2027, 1, 6, 0, 1, 0, 0, time.UTC) })
	count, err := resetter.ResetDue(context.Background())
	if err != nil || count != 3 {
		t.Fatalf("migrated credit reset count=%d err=%v want 3", count, err)
	}
	for id, want := range map[int64]string{lv1ID: "500", agentID: "400", memberID: "100"} {
		if row := awReadAccount(t, tx, id); !row.Balance.Equal(decimal.RequireFromString(want)) {
			t.Fatalf("migrated post-reset account %d balance=%s want %s", id, row.Balance, want)
		}
	}
	logs := awBalanceLogs(t, tx, memberID)
	if len(logs) != 5 || logs[0].ChangeType != "migration_opening" || logs[4].ChangeType != "credit_daily_reset" {
		t.Fatalf("migrated member ledger mismatch: %+v", logs)
	}
	running := decimal.Zero
	for _, entry := range logs {
		running = running.Add(entry.Amount)
		if !entry.BalanceAfter.Equal(running) {
			t.Fatalf("migrated member ledger running break: %+v running=%s", entry, running)
		}
	}
	if !running.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("migrated member ledger final=%s want 100", running)
	}
	t.Logf("migration rehearsal tree lv1=%d agent=%d member=%d bet=%d lifecycle reconciled", lv1ID, agentID, memberID, betID)
}

func TestAccountSaveDrawCashTransferIntegration(t *testing.T) {
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	router := newAccountWriteTestRouter(t, tx)
	rootID := awInsertAccount(t, tx, "awcashroot", 2, 0, 1, 2, "1000", "1000", "0")
	parentID := awInsertAccount(t, tx, "awcashparent", 3, rootID, 2, 2, "500", "500", "0")
	childID := awInsertAccount(t, tx, "awcashmember", 11, parentID, 3, 2, "0", "0", "0")

	refs := map[string]any{"memberId": childID, "operatorMemberId": parentID}
	code, out := awPost(t, router, "/api/manage/account/save-draw-balances", refs, awHeaders())
	if code != http.StatusOK {
		t.Fatalf("cash preview failed: code=%d out=%+v", code, out)
	}
	if balances := out["Data"].(map[string]any); fmt.Sprint(balances["balance"]) != "0" || fmt.Sprint(balances["operatorBalance"]) != "500" {
		t.Fatalf("cash preview balances=%+v", balances)
	}
	rootHeaders := map[string]string{"Authorization": "Bearer " + awMintToken(t, rootID)}
	code, _ = awPost(t, router, "/api/manage/account/save-draw-balances", refs, rootHeaders)
	if code != http.StatusForbidden {
		t.Fatalf("cash preview as a different operator: code=%d want 403", code)
	}

	deposit := map[string]any{
		"memberId": childID, "operatorMemberId": parentID, "saveToken": "aw-save-draw-deposit-1",
		"saveDrawType": 1, "amountList": []map[string]any{{"balanceGroup": 1, "amount": "200"}},
	}
	code, out = awPost(t, router, "/api/manage/account/save-draw", deposit, awHeaders())
	if code != http.StatusOK || int(out["Status"].(float64)) != 1 {
		t.Fatalf("cash deposit failed: code=%d out=%+v", code, out)
	}
	if got := awReadAccount(t, tx, parentID); !got.Balance.Equal(decimal.NewFromInt(300)) {
		t.Fatalf("parent after deposit=%s want 300", got.Balance)
	}
	if got := awReadAccount(t, tx, childID); !got.Balance.Equal(decimal.NewFromInt(200)) {
		t.Fatalf("child after deposit=%s want 200", got.Balance)
	}
	// 同一 saveToken 重放必须幂等，不得二次划转。
	code, out = awPost(t, router, "/api/manage/account/save-draw", deposit, awHeaders())
	if code != http.StatusOK || int(out["Status"].(float64)) != 1 {
		t.Fatalf("cash deposit replay failed: code=%d out=%+v", code, out)
	}
	if got := awReadAccount(t, tx, childID); !got.Balance.Equal(decimal.NewFromInt(200)) {
		t.Fatalf("replay changed child balance=%s", got.Balance)
	}
	withdraw := map[string]any{
		"memberId": childID, "operatorMemberId": parentID, "saveToken": "aw-save-draw-withdraw-1",
		"saveDrawType": 2, "amountList": []map[string]any{{"balanceGroup": 1, "amount": "50"}},
	}
	code, out = awPost(t, router, "/api/manage/account/save-draw", withdraw, awHeaders())
	if code != http.StatusOK || int(out["Status"].(float64)) != 1 {
		t.Fatalf("cash withdraw failed: code=%d out=%+v", code, out)
	}
	if got := awReadAccount(t, tx, parentID); !got.Balance.Equal(decimal.NewFromInt(350)) {
		t.Fatalf("parent after withdraw=%s want 350", got.Balance)
	}
	if got := awReadAccount(t, tx, childID); !got.Balance.Equal(decimal.NewFromInt(150)) {
		t.Fatalf("child after withdraw=%s want 150", got.Balance)
	}
	childLogs := awBalanceLogs(t, tx, childID)
	if len(childLogs) != 2 || childLogs[0].ChangeType != "cash_deposit" || childLogs[1].ChangeType != "cash_withdraw" {
		t.Fatalf("child cash logs mismatch: %+v", childLogs)
	}
	overdraw := map[string]any{
		"memberId": childID, "operatorMemberId": parentID, "saveToken": "aw-save-draw-overdraw-1",
		"saveDrawType": 1, "amountList": []map[string]any{{"balanceGroup": 1, "amount": "351"}},
	}
	code, _ = awPost(t, router, "/api/manage/account/save-draw", overdraw, awHeaders())
	if code != http.StatusBadRequest {
		t.Fatalf("overdraw code=%d want 400", code)
	}
	if got := awReadAccount(t, tx, childID); !got.Balance.Equal(decimal.NewFromInt(150)) {
		t.Fatalf("failed overdraw changed child balance=%s", got.Balance)
	}
	if got := awReadAccount(t, tx, parentID); !got.Balance.Equal(decimal.NewFromInt(350)) {
		t.Fatalf("failed overdraw changed parent balance=%s", got.Balance)
	}
	if child, parent := awBalanceLogs(t, tx, childID), awBalanceLogs(t, tx, parentID); len(child) != 2 || len(parent) != 2 {
		t.Fatalf("failed overdraw changed cash log counts, child=%d parent=%d", len(child), len(parent))
	}

	// 跨层级必须由目标账户 over_level_save_draw 显式开启。
	cross := map[string]any{
		"memberId": childID, "operatorMemberId": rootID, "saveToken": "aw-save-draw-cross-1",
		"saveDrawType": 1, "amountList": []map[string]any{{"balanceGroup": 1, "amount": "10"}},
	}
	code, _ = awPost(t, router, "/api/manage/account/save-draw", cross, awHeaders())
	if code != http.StatusForbidden {
		t.Fatalf("cross-level without flag code=%d want 403", code)
	}
	if err := tx.Exec(`UPDATE accounts SET over_level_save_draw=true WHERE member_id=?`, childID).Error; err != nil {
		t.Fatal(err)
	}
	cross["saveToken"] = "aw-save-draw-cross-2"
	code, out = awPost(t, router, "/api/manage/account/save-draw", cross, awHeaders())
	if code != http.StatusOK || int(out["Status"].(float64)) != 1 {
		t.Fatalf("cross-level with flag failed: code=%d out=%+v", code, out)
	}
	if got := awReadAccount(t, tx, rootID); !got.Balance.Equal(decimal.NewFromInt(990)) {
		t.Fatalf("root after cross-level deposit=%s want 990", got.Balance)
	}
}

func TestAccountRecycleCreditRemainderIntegration(t *testing.T) {
	db := accountWriteIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	router := newAccountWriteTestRouter(t, tx)
	parentID := awInsertAccount(t, tx, "awrecycleparent", 3, 0, 1, 1, "500", "500", "0")
	childID := awInsertAccount(t, tx, "awrecyclemember", 11, parentID, 3, 1, "40", "100", "0")
	body := map[string]any{"memberId": childID}
	code, out := awPost(t, router, "/api/manage/account/recycle", body, awHeaders())
	if code != http.StatusOK || int(out["Status"].(float64)) != 1 {
		t.Fatalf("recycle failed: code=%d out=%+v", code, out)
	}
	child := awReadAccount(t, tx, childID)
	if !child.Balance.IsZero() || !child.Credit.Equal(decimal.NewFromInt(60)) {
		t.Fatalf("child after recycle balance=%s credit=%s want 0/60", child.Balance, child.Credit)
	}
	if got := awReadAccount(t, tx, parentID); !got.Balance.Equal(decimal.NewFromInt(540)) {
		t.Fatalf("parent after recycle=%s want 540", got.Balance)
	}
	logs := awBalanceLogs(t, tx, childID)
	if len(logs) != 1 || logs[0].ChangeType != "credit_recycle" || !logs[0].Amount.Equal(decimal.NewFromInt(-40)) {
		t.Fatalf("child recycle log mismatch: %+v", logs)
	}
	// 非管理员（代理 bearer）不得回收额度。
	bearer := map[string]string{"Authorization": "Bearer " + awMintToken(t, parentID)}
	code, _ = awPost(t, router, "/api/manage/account/recycle", map[string]any{"memberId": childID}, bearer)
	if code != http.StatusForbidden {
		t.Fatalf("agent recycle code=%d want 403", code)
	}
}
