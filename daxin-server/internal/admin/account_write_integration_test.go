package admin

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
	"time"

	"daxin-server/internal/auth"
	"daxin-server/internal/config"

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
