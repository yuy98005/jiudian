package bet

import (
	"fmt"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"daxin-server/internal/auth"
	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/logger"
)

// These tests need real commits, including after losing a response. Keep all
// committed fixtures on a dedicated socket-only rehearsal cluster.
func disposablePlateDB(t *testing.T) *gorm.DB {
	t.Helper()
	if !strings.HasPrefix(os.Getenv("DAXIN_DATABASE_URL"), "host=/tmp/daxin-riz1578-") {
		t.Skip("requires a disposable RIZ-1578 cluster with the catalog imported")
	}
	return betIntegrationDB(t).Session(&gorm.Session{Logger: logger.Default.LogMode(logger.Silent)})
}

func TestMemberPlateMixed(t *testing.T) {
	db := disposablePlateDB(t)
	if err := db.Exec(`INSERT INTO accounts (member_id,account,member_level,parent_id,balance) VALUES
 (915620,'qa_handicap_915621_parent',2,0,1000),(915621,'qa_handicap_915621',11,915620,1000)`).Error; err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Exec("DELETE FROM bet_shares WHERE bet_id IN (SELECT id FROM bets WHERE member_id=915621)").Error; err != nil {
			t.Error(err)
		}
		for _, table := range []string{"balance_logs", "item_exposure", "bets", "member_plate_receipts", "account_water", "account_bet_limit", "accounts"} {
			if err := db.Exec("DELETE FROM " + table + " WHERE member_id IN (915620,915621)").Error; err != nil {
				t.Error(err)
			}
		}
	})
	if err := db.Exec(`INSERT INTO account_water(member_id,game_id,setting_market_id,handicap_id,water_rate) VALUES (915621,2002,21002,4,0),(915621,2002,21003,1,0.2)`).Error; err != nil {
		t.Fatal(err)
	}
	gin.SetMode(gin.TestMode)
	r := gin.New()
	svc := newTestBetService(t, db, &fakeDrawProvider{period: &draw.Period{PeriodNo: "20260105001"}})
	state := filepath.Join(t.TempDir(), "state.json")
	bridge := auth.NewHandler(nil, "test-only")
	bridge.SetBridgeStateFile(state)
	NewHandler(svc, bridge, "private-bridge").RegisterRoutes(r)
	NewConfigWriteHandler(db, "test-only", nil).RegisterRoutes(r)
	server := httptest.NewServer(r)
	defer server.Close()
	cmd := exec.Command("python3", "../../../tests/test_riz1578_mixed.py", "-v")
	cmd.Env = append(os.Environ(), "DAXIN_GO_BASE_URL="+server.URL, "DAXIN_GO_CONFIG_SYNC=1", "DAXIN_ADMIN_TOKEN=test-only", "RIZ1578_MIXED=1", "DAXIN_STATE_FILE="+state, "DAXIN_BETS_FILE="+state+".bets", "DAXIN_SESSION_BRIDGE_SECRET=private-bridge")
	out, err := cmd.CombinedOutput()
	t.Log(string(out))
	var bets []Bet
	if err := db.Where("member_id=915621").Order("id").Find(&bets).Error; err != nil {
		t.Fatal(err)
	}
	if len(bets) != 30 {
		t.Fatalf("got %d bets, expected 30", len(bets))
	}
	for i, b := range bets {
		stage, game := i/10, (i%10)/2
		h := []int{1, 3, 1}[stage]
		odds := []string{"1.9827", "1.9827", "1.9827", "1.9826", "49.38"}[game]
		water := []string{"0.865", "0.865", "0.865", "0.865", "0.85"}[game]
		if h == 3 {
			odds = []string{"1.9227", "1.9227", "1.9227", "1.9226", "47.22"}[game]
			water = []string{"3.865", "3.333", "3.865", "3.865", "3.85"}[game]
		}
		if b.GameID != []int{2001, 2002, 2103, 2202, 2300}[game] || b.HandicapID != h || !b.Odds.Equal(decimal.RequireFromString(odds)) || !b.WaterRate.Equal(decimal.RequireFromString(water)) {
			t.Fatalf("snapshot %d: %v", i, b)
		}

		t.Log(b.GameID, b.HandicapID, b.Odds, b.WaterRate)
	}
	var ok bool
	if e := db.Raw(`SELECT NOT plate_pending AND handicap_id=1 AND
 (SELECT count(*) FROM member_plate_receipts WHERE member_id=915621)=2 AND
 (SELECT water_rate FROM account_water WHERE member_id=915621 AND setting_market_id=21003 AND handicap_id=1)=0.2 AND
 (SELECT water_rate FROM account_water WHERE member_id=915621 AND setting_market_id=21002 AND handicap_id=3)=3.333 AND
 (SELECT water_rate FROM account_water WHERE member_id=915621 AND setting_market_id=21002 AND handicap_id=4)=0
 FROM accounts WHERE member_id=915621`).Scan(&ok).Error; e != nil || !ok {
		t.Fatalf("unexpected final state: %v", e)
	}
	if err != nil {
		t.Fatal(err)
	}
}

const plateURL = "/api/manage/member/limit-water"

func platePayload(t *testing.T, db *gorm.DB, mid int64, key string, hid int) map[string]any {
	t.Helper()
	target, err := loadTargetAccount(db, mid)
	if err != nil || target == nil {
		t.Fatal(err)
	}
	body := cwLimitWaterPayload(mid, "2", "100", "500", "0.1")
	body["account"] = target.Account
	body["plate"] = map[string]any{"handicapId": hid, "allowed": []int{1, 3}, "requestId": key, "expectedVersion": 0}
	return body
}

func TestConfigWriteMemberPlateAtomic(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	r, _ := newConfigWriteRouter(t, tx)
	post := func(body map[string]any, want int) {
		t.Helper()
		code, result := cwPost(t, r, plateURL, body, cwAdminHeaders())
		if code != want {
			t.Fatalf("got %d want %d: %v", code, want, result)
		}
	}
	checkRollback := func() {
		t.Helper()
		var ok bool
		if err := tx.Raw(`SELECT handicap_id=3 AND NOT plate_pending AND
 NOT EXISTS (SELECT FROM account_water WHERE member_id=accounts.member_id) AND
 NOT EXISTS (SELECT FROM account_bet_limit WHERE member_id=accounts.member_id) AND
 NOT EXISTS (SELECT FROM member_plate_receipts WHERE member_id=accounts.member_id)
 FROM accounts WHERE member_id=?`, fx.memberID).Scan(&ok).Error; err != nil || !ok {
			t.Fatalf("partial write: %v", err)
		}
	}
	makeBody := func() map[string]any { return platePayload(t, tx, fx.memberID, "first", 1) }
	other, _ := loadTargetAccount(tx, fx.otherID)
	for _, change := range []func(map[string]any){
		func(b map[string]any) { b["account"] = "missing" },
		func(b map[string]any) { b["memberId"] = int64(999999999) },
		func(b map[string]any) { b["plate"].(map[string]any)["allowed"] = []int{3} },
		func(b map[string]any) { b["plate"].(map[string]any)["operator"] = other.Account },
		func(b map[string]any) { items := b["items"].([]map[string]any); b["items"] = append(items, items[0]) },
		func(b map[string]any) {
			items := b["items"].([]map[string]any)
			b["items"] = append(items, map[string]any{"settingMarketId": 999999, "water": items[0]["water"]})
		},
		func(b map[string]any) {
			cells := b["items"].([]map[string]any)[0]["water"].([]map[string]any)
			cells[1]["handicapId"] = 1
		},
	} {
		body := makeBody()
		change(body)
		post(body, 400)
		checkRollback()
	}
	post(platePayload(t, tx, fx.agent2ID, "agent", 1), 400)
	execSQL := func(sql string, args ...any) {
		t.Helper()
		if err := tx.Exec(sql, args...).Error; err != nil {
			t.Fatal(err)
		}
	}
	execSQL("INSERT INTO account_bet_limit(member_id,game_id,setting_market_id,one_bet_min,one_bet_max,one_item_max) VALUES (?,2001,21002,2,50,500)", fx.agent2ID)
	post(makeBody(), 400)
	checkRollback()
	execSQL("DELETE FROM account_bet_limit WHERE member_id=?", fx.agent2ID)
	execSQL("INSERT INTO account_water(member_id,game_id,setting_market_id,handicap_id,water_rate) VALUES (?,2001,21002,9,0)", fx.agent2ID)
	post(makeBody(), 400)
	checkRollback()
	execSQL("DELETE FROM account_water WHERE member_id=?", fx.agent2ID)
	// Exception after both child tables have been written.
	execSQL("CREATE FUNCTION pg_temp.reject_plate() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'plate failure'; END $$")
	execSQL("CREATE TRIGGER reject_plate BEFORE UPDATE OF handicap_id ON accounts FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_plate()")
	post(makeBody(), 500)
	checkRollback()
	execSQL("DROP TRIGGER reject_plate ON accounts")
	post(makeBody(), 200)
	post(makeBody(), 200)
	changed := makeBody()
	changed["items"].([]map[string]any)[0]["oneBetMax"] = 50
	post(changed, 400)
	confirm := makeBody()
	confirm["plate"].(map[string]any)["confirm"] = true
	post(confirm, 200)
	post(confirm, 200)
	post(platePayload(t, tx, fx.memberID, "stale", 3), 400)
	var count int64
	if err := tx.Table("member_plate_receipts").Where("member_id=?", fx.memberID).Count(&count).Error; err != nil || count != 1 {
		t.Fatalf("receipt count %d: %v", count, err)
	}
}

func TestMemberPlateConcurrent(t *testing.T) {
	db := disposablePlateDB(t)
	mid := createBetTestAccount(t, db, "10")
	defer func() {
		for _, table := range []string{"member_plate_receipts", "account_water", "account_bet_limit", "accounts"} {
			if err := db.Exec("DELETE FROM "+table+" WHERE member_id=?", mid).Error; err != nil {
				t.Error(err)
			}
		}
	}()
	r, _ := newConfigWriteRouter(t, db)
	start := make(chan struct{})
	results := make(chan int, 2)
	for _, h := range []int{1, 3} {
		body := platePayload(t, db, mid, fmt.Sprint(h), h)
		go func() {
			<-start
			code, _ := cwPost(t, r, plateURL, body, cwAdminHeaders())
			results <- code
		}()
	}
	close(start)
	a, b := <-results, <-results
	if !(a == 200 && b == 400 || a == 400 && b == 200) {
		t.Fatalf("concurrent responses %d %d", a, b)
	}
}
