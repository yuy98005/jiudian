package bet

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"golang.org/x/crypto/bcrypt"
	"gorm.io/gorm/logger"
)

func TestFollowReverseNineGames(t *testing.T) {
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	for _, game := range draw.GameIDs() {
		family, _ := draw.GameType(game)
		count := 0
		for _, row := range catalog.Rows(family) {
			other, _, ok := reverseFollowBet(catalog, game, row.BetNo)
			if !ok {
				continue
			}
			count++
			if original, _, ok := reverseFollowBet(catalog, game, other); !ok || original != row.BetNo {
				t.Fatalf("game %d: %d -> %d -> %d", game, row.BetNo, other, original)
			}
		}
		if want := [...]int{0, 54, 26, 78, 4}[family]; count != want {
			t.Fatalf("game %d: %d reversible items, want %d", game, count, want)
		}
	}
	for _, test := range [][3]int{
		{2001, 200201, 200202}, {2002, 205401, 205402}, {2003, 210302, 210301},
		{2102, 101402, 101401}, {2103, 105301, 105302}, {2202, 408701, 408702},
		{2203, 400601, 400602}, {2300, 1300201, 1300202}, {2301, 1300301, 1300302},
		{2001, 201101, 0}, {2102, 101403, 0}, {2202, 401801, 0},
		{2203, 405401, 0}, {2301, 1300104, 0}, {2001, 1300201, 0},
	} {
		got, _, ok := reverseFollowBet(catalog, test[0], test[1])
		if got != test[2] || ok != (test[2] != 0) {
			t.Fatalf("%v: reverse got %d/%v", test, got, ok)
		}
	}
}

func TestFollowAmountAndSplit(t *testing.T) {
	for _, test := range []struct {
		source, dispatch, want string
		rate                   int
	}{{"100", "60", "12", 20}, {"100", "40", "8", 20}, {"4.27", "100", "2.14", 50}, {"8.02", "50", "2.01", 50}, {"2", "1", "0", 1}} {
		if got := followAmount(decimal.RequireFromString(test.source), test.rate, decimal.RequireFromString(test.dispatch)); got.String() != test.want {
			t.Fatalf("%+v: got %s", test, got)
		}
	}
	for _, test := range []struct {
		amount, cap string
		units, n    int
		stop        bool
	}{{"198", "2", 1, 99, false}, {"200", "2", 1, 100, false}, {"202", "2", 1, 0, true},
		{"500", "2", 1, 0, true}, {"4.01", "2", 1, 3, false}, {"4.01", "6", 2, 2, false}} {
		amount, cap := decimal.RequireFromString(test.amount), decimal.RequireFromString(test.cap)
		rows, stop := followSplit(amount, cap, test.units)
		if stop != test.stop || len(rows) != test.n {
			t.Fatalf("%+v: %d/%v", test, len(rows), stop)
		}
		var sum decimal.Decimal
		for _, row := range rows {
			sum = sum.Add(row)
			if row.Mul(decimal.NewFromInt(int64(test.units))).GreaterThan(cap) {
				t.Fatalf("%+v: split %s exceeds cap", test, row)
			}
		}
		if !stop && !sum.Equal(amount) {
			t.Fatalf("%+v: sum %s != %s", test, sum, amount)
		}
	}
}

type followTestAuth map[string]int64

func (a followTestAuth) ParseToken(token string) (int64, bool) {
	id, ok := a[token]
	return id, ok
}

func TestFollowBetHTTPPostgresLifecycle(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	tx.Logger = logger.Default.LogMode(logger.Silent)
	defer tx.Rollback()
	ctx := context.Background()
	owner := createBetChainAccount(t, tx, LevelLv1, 0, 0, "0", "90")
	other := createBetChainAccount(t, tx, LevelLv1, 0, 0, "0", "90")
	sourceMember := createBetChainAccount(t, tx, 11, owner, LevelLv1, "1000", "0")
	first := createBetChainAccount(t, tx, 11, owner, LevelLv1, "1000", "0")
	second := createBetChainAccount(t, tx, 11, owner, LevelLv1, "1000", "0")
	unfunded := createBetChainAccount(t, tx, 11, owner, LevelLv1, "1", "0")
	paused := createBetChainAccount(t, tx, 11, owner, LevelLv1, "1000", "0")
	if err := tx.Model(&accountMoneyRow{}).Where("member_id = ?", paused).Update("is_paused", true).Error; err != nil {
		t.Fatal(err)
	}
	const game, firstBet, reverseBet, period = 2001, 201201, 201202, "20260105001"
	drawTime, _ := draw.PeriodDrawUnix(game, period)
	provider := &fakeDrawProvider{period: &draw.Period{GameID: game, PeriodNo: period}, result: &draw.Result{
		GameID: game, PeriodNo: period, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawTime, 0),
	}}
	svc := newTestBetService(t, tx, provider)
	today := time.Now().In(followLocation).Format(time.DateOnly)
	now, _ := time.ParseInLocation(time.DateOnly, today, followLocation)
	svc.SetClock(func() time.Time { return now.Add(12 * time.Hour) })
	router := gin.New()
	handler := NewHandler(svc, followTestAuth{"agent": owner, "other": other, "source": sourceMember})
	handler.RegisterRoutes(router)
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	keyPath := filepath.Join(t.TempDir(), "local-key.pem")
	if err := os.WriteFile(keyPath, pem.EncodeToMemory(&pem.Block{Type: "RSA PRIVATE KEY", Bytes: x509.MarshalPKCS1PrivateKey(key)}), 0600); err != nil {
		t.Fatal(err)
	}
	if err := handler.RegisterFollowBetRoutes(router, keyPath); err != nil {
		t.Fatal(err)
	}
	memberAccount := func(id int64) string {
		t.Helper()
		var name string
		if err := tx.Raw(`SELECT account FROM accounts WHERE member_id = ?`, id).Row().Scan(&name); err != nil {
			t.Fatal(err)
		}
		return name
	}
	password := hex.EncodeToString(key.N.Bytes()[:12])
	hash, err := bcrypt.GenerateFromPassword([]byte(password), bcrypt.MinCost)
	if err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec("UPDATE accounts SET password_hash = ? WHERE member_id = ?", string(hash), first).Error; err != nil {
		t.Fatal(err)
	}
	info := func(name, password string) string {
		t.Helper()
		encrypted, err := rsa.EncryptPKCS1v15(rand.Reader, &key.PublicKey, []byte(name+","+password+",local"))
		if err != nil {
			t.Fatal(err)
		}
		return fmt.Sprintf(`{"Info":"%s","DispatchRate":"100"}`, hex.EncodeToString(encrypted))
	}
	httpServer := httptest.NewServer(router)
	defer httpServer.Close()
	request := func(method, path, token string, form url.Values, idem string, wantStatus int) json.RawMessage {
		t.Helper()
		req, err := http.NewRequestWithContext(ctx, method, httpServer.URL+path, strings.NewReader(form.Encode()))
		if err != nil {
			t.Fatal(err)
		}
		req.Header.Set("Authorization", "Bearer "+token)
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		if idem != "" {
			req.Header.Set("Idempotency-Key", idem)
		}
		resp, err := httpServer.Client().Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		raw, err := io.ReadAll(resp.Body)
		if err != nil {
			t.Fatal(err)
		}
		var envelope struct {
			Status int
			Data   json.RawMessage
		}
		if json.Unmarshal(raw, &envelope) != nil || envelope.Status != wantStatus {
			t.Fatalf("%s %s: HTTP %d, body %s; wanted status %d", method, path, resp.StatusCode, raw, wantStatus)
		}
		return envelope.Data
	}
	settingForm := func(id, target int64, name string, rate, orientation int, allocations string) url.Values {
		data := fmt.Sprintf(`{"FollowBetSettingId":"%d","FollowBetName":"%s","FollowBetTargetIds":["%d"],"FollowBetRate":"%d","FollowBetOrientation":"%d","GameIds":["2001"],"FollowBetMembers":[%s]}`, id, name, target, rate, orientation, allocations)
		return url.Values{"Data": {data}}
	}
	member := func(id int64, rate int) string {
		return fmt.Sprintf(`{"MemberId":"%d","DispatchRate":"%d"}`, id, rate)
	}
	add := func(name string, target int64, rate, orientation int, allocations string) int64 {
		t.Helper()
		request("POST", "/FollowBet/AddFollowBetSetting", "agent", settingForm(0, target, name, rate, orientation, allocations), "", 1)
		var row followSetting
		if err := tx.Where("name = ? AND owner_id = ?", name, owner).Take(&row).Error; err != nil {
			t.Fatal(err)
		}
		return row.ID
	}
	idForm := func(id int64) url.Values { return url.Values{"followBetSettingId": {strconv.FormatInt(id, 10)}} }
	change := func(id int64, enabled bool) {
		t.Helper()
		form := idForm(id)
		form.Set("followBetStatus", strconv.Itoa(followStatus(enabled)))
		request("POST", "/FollowBet/ChangeStatus", "agent", form, "", 1)
	}
	submit := func(amount, key string) uint64 {
		t.Helper()
		payload := fmt.Sprintf(`{"GameId":2001,"PeriodNo":"%s","BetItems":[{"BetNo":201201,"Odds":1.9827,"BetMoney":"%s"}]}`, period, amount)
		data := request("POST", "/Bet/DoBet", "source", url.Values{"betParams": {payload}}, key, 1)
		var out PlaceData
		if err := json.Unmarshal(data, &out); err != nil || len(out.BetItems) != 1 || out.BetItems[0].BetID == 0 {
			t.Fatalf("source placement not accepted: %s (%v)", data, err)
		}
		return out.BetItems[0].BetID
	}
	drain := func(want int) {
		t.Helper()
		for i := 0; i <= want; i++ {
			did, err := svc.processFollowIntent(ctx)
			if err != nil || did != (i < want) {
				t.Fatalf("copy attempt %d of %d: did=%v err=%v", i, want, did, err)
			}
		}
	}
	verify := func(source uint64, expected map[int64]string, no map[int64]int, reasons ...string) {
		t.Helper()
		var rows []Bet
		if err := tx.Where("follow_bet_source_id = ?", source).Find(&rows).Error; err != nil || len(rows) != len(expected) {
			t.Fatalf("source %d copies=%d expected=%d err=%v", source, len(rows), len(expected), err)
		}
		for _, b := range rows {
			var wallet balanceLog
			if err := tx.Where("member_id = ? AND ref_id = ? AND change_type = 'bet'", b.MemberID, strconv.FormatUint(b.ID, 10)).Take(&wallet).Error; err != nil {
				t.Fatal(err)
			}
			var shares int64
			if err := tx.Model(&BetShare{}).Where("bet_id = ?", b.ID).Count(&shares).Error; err != nil {
				t.Fatal(err)
			}
			if b.BetMoney.String() != expected[b.MemberID] || b.BetNo != no[b.MemberID] || shares < 2 || !wallet.Amount.Equal(b.TotalMoney.Neg()) {
				t.Fatalf("unexpected copy account=%d BetNo=%d amount=%s shares=%d debit=%s", b.MemberID, b.BetNo, b.BetMoney, shares, wallet.Amount)
			}
		}
		var got []string
		if err := tx.Model(&followLog{}).Where("source_bet_id = ? AND kind = 'rejected'", source).Pluck("description", &got).Error; err != nil {
			t.Fatal(err)
		}
		for _, reason := range reasons {
			if !strings.Contains(strings.Join(got, "|"), reason) {
				t.Fatalf("rejection %q missing: %v", reason, got)
			}
		}
		if len(got) != len(reasons) {
			t.Fatalf("unexpected rejection count: %v, want %v", got, reasons)
		}
	}

	regular := add("正跟", sourceMember, 20, 1, member(first, 60)+","+member(second, 40))
	reverse := add("反跟", sourceMember, 20, 2, info(memberAccount(first), password))
	reject := add("拒单", sourceMember, 100, 1, member(unfunded, 50)+","+member(paused, 50))
	recursive := add("禁止递归", first, 100, 1, member(second, 100))
	request("GET", "/FollowBet/GetFollowBetDetail?"+idForm(regular).Encode(), "other", nil, "", 2)
	request("GET", "/FollowBet/GetFollowBetList", "source", nil, "", 2)
	request("POST", "/FollowBet/AddFollowBetSetting", "agent", settingForm(0, other, "跨树", 100, 1, member(first, 100)), "", 2)
	stopped := submit("100", "follow-stopped-001")
	drain(0)
	verify(stopped, nil, nil)
	change(regular, true)
	change(reject, true)
	change(recursive, true)
	id := submit("100", "follow-positive-01")
	var pendingOutside int64
	if err := db.Model(&followLog{}).Where("source_bet_id = ?", id).Count(&pendingOutside).Error; err != nil || pendingOutside != 0 {
		t.Fatalf("uncommitted copy intents visible: count=%d err=%v", pendingOutside, err)
	}
	if again := submit("100", "follow-positive-01"); again != id {
		t.Fatalf("receipt replay accepted as new source: %d vs %d", again, id)
	}
	drain(4)
	verify(id, map[int64]string{first: "12", second: "8"}, map[int64]int{first: firstBet, second: firstBet}, "余额不足", "账号已被停押")
	change(regular, false)
	change(reject, false)
	change(reverse, true)
	id = submit("100", "follow-reverse-001")
	drain(1)
	verify(id, map[int64]string{first: "20"}, map[int64]int{first: reverseBet})
	detail := request("GET", "/FollowBet/GetFollowBetDetail?"+idForm(reverse).Encode(), "agent", nil, "", 1)
	if strings.Contains(string(detail), `"Info"`) || !strings.Contains(string(detail), `"FollowBetOrientation":2`) {
		t.Fatalf("invalid detail: %s", detail)
	}
	pending := submit("100", "follow-before-edit")
	request("POST", "/FollowBet/UpdateFollowBetSetting", "agent", settingForm(reverse, sourceMember, "反跟", 40, 2, info(memberAccount(second), "")), "", 2)
	request("POST", "/FollowBet/UpdateFollowBetSetting", "agent", settingForm(reverse, sourceMember, "反跟", 40, 2, info(memberAccount(first), "")), "", 1)
	drain(1)
	verify(pending, nil, nil, "已停止、删除或修改")
	id = submit("50", "follow-after-edit1")
	drain(1)
	verify(id, map[int64]string{first: "20"}, map[int64]int{first: reverseBet})

	deal, _, err := resolveDealOdds(tx, svc.odds, game, reverseBet, 1)
	if err != nil || deal.Group == nil {
		t.Fatal("reverse market limits missing")
	}
	limit := AccountBetLimit{MemberID: first, GameID: game, SettingMarketID: deal.Group.SettingMarketID,
		OneBetMin: decimal.NewFromInt(2), OneBetMax: decimal.NewFromInt(500), OneItemMax: decimal.NewFromInt(50)}
	if err := tx.Create(&limit).Error; err != nil {
		t.Fatal(err)
	}
	id = submit("50", "follow-item-limit1")
	drain(1)
	verify(id, nil, nil, "超过单项最高限额")
	// First split can fit the cumulative cap; second cannot. Neither may persist.
	if err := tx.Model(&limit).Updates(map[string]any{"one_bet_max": 5, "one_item_max": 47}).Error; err != nil {
		t.Fatal(err)
	}
	id = submit("50", "follow-split-undo1")
	drain(1)
	verify(id, nil, nil, "超过单项最高限额")
	if err := tx.Model(&limit).Updates(map[string]any{"one_bet_max": 2, "one_item_max": 500}).Error; err != nil {
		t.Fatal(err)
	}
	request("POST", "/FollowBet/UpdateFollowBetSetting", "agent", settingForm(reverse, sourceMember, "反跟", 1000, 2, member(first, 100)), "", 1)
	id = submit("30", "follow-system-stop")
	drain(1)
	verify(id, nil, nil, "拆单超过100笔")
	id = submit("10", "follow-after-stop1")
	drain(0)
	verify(id, nil, nil)
	logs := request("GET", "/FollowBet/GetFollowBetLog?GameId=2001&"+idForm(reverse).Encode(), "agent", nil, "", 1)
	if !strings.Contains(string(logs), `"RecordCount":6`) || !strings.Contains(string(logs), "拆单超过100笔") {
		t.Fatalf("unexpected copy log summary: %s", logs)
	}
	request("POST", "/FollowBet/DeleteFollowBetSetting/", "agent", idForm(reverse), "", 1)
	request("GET", "/FollowBet/GetFollowBetDetail?"+idForm(reverse).Encode(), "agent", nil, "", 2)
	request("GET", "/FollowBet/GetFollowBetList", "agent", nil, "", 1)
	settlement := NewSettlementService(tx, provider, nil)
	settlement.SetClock(svc.now)
	if n, err := settlement.SettleDue(ctx); err != nil || n < 4 {
		t.Fatalf("normal settlement: n=%d err=%v", n, err)
	}
	var settled int64
	if err := tx.Model(&Bet{}).Where("member_id IN ? AND follow_bet_source_id IS NOT NULL AND settle_status = 1", []int64{first, second}).Count(&settled).Error; err != nil || settled != 4 {
		t.Fatalf("settled copies after delete=%d err=%v", settled, err)
	}
}
