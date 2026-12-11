package bet

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// createCommittedBetAccount 供真正并发用例使用：行必须对其他连接/事务可见，
// 因此不能像普通集成测试一样只存在于外层 rollback 事务里。t.Cleanup 只删本测试行。
func createCommittedBetAccount(t *testing.T, db *gorm.DB, balance string) int64 {
	t.Helper()
	accountName := fmt.Sprintf("m3conc_%d", time.Now().UnixNano())
	var memberID int64
	err := db.Raw(`INSERT INTO accounts (account, nickname, member_level, balance)
		VALUES (?, ?, 11, ?) RETURNING member_id`, accountName, accountName, balance).Scan(&memberID).Error
	if err != nil {
		t.Fatalf("create committed account: %v", err)
	}
	t.Cleanup(func() {
		_ = db.Exec(`DELETE FROM bet_share_results WHERE bet_id IN (SELECT id FROM bets WHERE member_id = ?)`, memberID).Error
		_ = db.Exec(`DELETE FROM bet_shares WHERE bet_id IN (SELECT id FROM bets WHERE member_id = ?)`, memberID).Error
		_ = db.Exec(`DELETE FROM balance_logs WHERE member_id = ?`, memberID).Error
		_ = db.Exec(`DELETE FROM item_exposure WHERE member_id = ?`, memberID).Error
		_ = db.Exec(`DELETE FROM bets WHERE member_id = ?`, memberID).Error
		_ = db.Exec(`DELETE FROM accounts WHERE member_id = ?`, memberID).Error
	})
	return memberID
}

// 并发扣款门禁：同一会员两笔并发请求合计超过余额时，账户行锁必须让其中一笔看到
// 最新余额并拒单；不得出现两笔都成交、余额变负或重复扣款流水。
func TestPlaceConcurrentDeductionDoesNotOverdraw(t *testing.T) {
	db := betIntegrationDB(t)
	memberID := createCommittedBetAccount(t, db, "10")

	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, db, provider)
	deal, exists, err := resolveDealOdds(db, svc.odds, 2001, 201101, 1)
	if err != nil || !exists {
		t.Fatalf("resolve odds exists=%v err=%v", exists, err)
	}
	if deal.IsPaused != 0 {
		t.Fatalf("test item unexpectedly paused")
	}

	request := PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []PlaceItem{{
			BetNo: 201101, BetNoFullName: "冠军-大",
			Odds: deal.Odds, BetMoney: decimal.RequireFromString("6"),
		}},
	}
	type attempt struct {
		outcome *PlaceOutcome
		err     error
	}
	start := make(chan struct{})
	attempts := make(chan attempt, 2)
	var wg sync.WaitGroup
	for i := 0; i < 2; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			outcome, err := svc.Place(context.Background(), memberID, request)
			attempts <- attempt{outcome: outcome, err: err}
		}()
	}
	close(start)
	wg.Wait()
	close(attempts)

	success, insufficient := 0, 0
	for item := range attempts {
		if item.err != nil {
			t.Fatalf("place err: %v", item.err)
		}
		if item.outcome == nil || item.outcome.Data == nil || len(item.outcome.Data.BetItems) != 1 {
			t.Fatalf("unexpected outcome: %+v", item.outcome)
		}
		row := item.outcome.Data.BetItems[0]
		switch {
		case row.Status == 1:
			success++
		case row.Status == 3 && row.FailReason == "余额不足":
			insufficient++
		default:
			t.Fatalf("unexpected item result: %+v", row)
		}
	}
	if success != 1 || insufficient != 1 {
		t.Fatalf("success/insufficient=%d/%d want 1/1", success, insufficient)
	}

	var account accountMoneyRow
	if err := db.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}
	if !account.Balance.Equal(decimal.RequireFromString("4")) {
		t.Fatalf("balance=%s want exactly 4 after one 6 yuan bet", account.Balance)
	}
	var betCount, betLogCount int64
	db.Model(&Bet{}).Where("member_id = ?", memberID).Count(&betCount)
	db.Model(&balanceLog{}).Where("member_id = ? AND change_type='bet'", memberID).Count(&betLogCount)
	if betCount != 1 || betLogCount != 1 {
		t.Fatalf("bet/log count=%d/%d want 1/1", betCount, betLogCount)
	}
}

type bridgeParserStub struct {
	memberID int64
	name     string
	ok       bool
}

func (f bridgeParserStub) ParseToken(token string) (int64, bool) { return 0, false }

func (f bridgeParserStub) ParseBridgeSessionCookie(value string, secret string) (int64, bool) {
	return f.memberID, f.ok
}

func (f bridgeParserStub) ParseBridgeSessionValue(value string, secret string) (int64, string, bool) {
	return f.memberID, f.name, f.ok
}

// 桥接 cookie 的 id 是 sim/真实站口径，和本地 Go 库 member_id 可能不同；
// DoBet 必须像报表/监控一样用 cookie 内账号名兜底，否则 QA 账号会在资金写路径 500。
func TestBridgeSessionMemberIDFallsBackToAccountName(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	memberID := createBetTestAccount(t, tx, "100")
	var account accountMoneyRow
	if err := tx.Where("member_id = ?", memberID).First(&account).Error; err != nil {
		t.Fatal(err)
	}

	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	parser := bridgeParserStub{memberID: memberID + 100000, name: account.Account, ok: true}
	handler := NewHandler(svc, parser, "unit-bridge-secret")

	gin.SetMode(gin.TestMode)
	recorder := httptest.NewRecorder()
	ctx, _ := gin.CreateTestContext(recorder)
	req := httptest.NewRequest(http.MethodPost, "/Bet/DoBet", nil)
	req.AddCookie(&http.Cookie{Name: "daxin_go_session", Value: "unit-cookie"})
	ctx.Request = req
	got, ok := handler.memberID(ctx)
	if !ok || got != memberID {
		t.Fatalf("memberID=%d ok=%v want account-name fallback to %d", got, ok, memberID)
	}
}

// 跨游戏隔离门禁：game_odds_overrides 的主键含 game_id；同一 BetNo 在同类
// 赛车游戏间也不能互相串赔率，更不能影响其他游戏类型。
func TestOddsOverrideDoesNotLeakAcrossGames(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	odds, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	baseline, exists := odds.Lookup(2001, 201201)
	if !exists {
		t.Fatalf("baseline type1 bet missing")
	}
	// 在事务内先清掉可能存在的同键 override；rollback 会恢复测试前数据。
	for _, gid := range []int{2001, 2002, 2003} {
		if err := tx.Exec(`DELETE FROM game_odds_overrides WHERE game_id=? AND bet_no=?`, gid, 201201).Error; err != nil {
			t.Fatalf("clear override game=%d: %v", gid, err)
		}
	}
	if err := tx.Exec(`INSERT INTO game_odds_overrides (game_id,bet_no,odds,is_paused,updated_by)
		VALUES (2001,201201,2.500000,0,'gate-cross-game')`).Error; err != nil {
		t.Fatalf("insert override: %v", err)
	}
	row2001, exists, err := lookupEffectiveOdds(tx, odds, 2001, 201201)
	if err != nil || !exists {
		t.Fatalf("lookup 2001 exists=%v err=%v", exists, err)
	}
	if !row2001.Odds.Equal(decimal.RequireFromString("2.5")) {
		t.Fatalf("2001 odds=%s want override 2.5", row2001.Odds)
	}
	for _, gid := range []int{2002, 2003} {
		row, exists, err := lookupEffectiveOdds(tx, odds, gid, 201201)
		if err != nil || !exists {
			t.Fatalf("lookup %d exists=%v err=%v", gid, exists, err)
		}
		if !row.Odds.Equal(baseline.Odds) {
			t.Fatalf("game %d odds=%s leaked override; want baseline %s", gid, row.Odds, baseline.Odds)
		}
	}
}
