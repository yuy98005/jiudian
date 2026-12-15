package bet

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"reflect"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

type wayBetTestAuth map[string]int64

func (a wayBetTestAuth) ParseToken(token string) (int64, bool) {
	member, ok := a[token]
	return member, ok
}

type wayBetTestDraw struct {
	period draw.Period
	nums   map[string][]int
}

func (d *wayBetTestDraw) CurrentPeriod(_ context.Context, game int) (*draw.Period, error) {
	p := d.period
	p.GameID = game
	return &p, nil
}

func (d *wayBetTestDraw) Result(_ context.Context, game int, period string) (*draw.Result, error) {
	numbers := d.nums[period]
	if numbers == nil {
		return nil, draw.ErrPeriodNotDrawn
	}
	return &draw.Result{GameID: game, PeriodNo: period, Numbers: numbers}, nil
}

type wayBetTestResponse struct {
	Status int
	Data   json.RawMessage
}

func wayBetHTTP(t *testing.T, base, token, path string, game int, form url.Values, wantStatus int) json.RawMessage {
	t.Helper()
	method := http.MethodGet
	var body io.Reader
	if form != nil {
		method, body = http.MethodPost, strings.NewReader(form.Encode())
	}
	req, err := http.NewRequest(method, base+path, body)
	if err != nil {
		t.Fatal(err)
	}
	if form != nil {
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	if game != 0 {
		req.AddCookie(&http.Cookie{Name: "daxin_game_id", Value: strconv.Itoa(game)})
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	var out wayBetTestResponse
	if err := json.NewDecoder(resp.Body).Decode(&out); err != nil {
		t.Fatalf("%s decode: %v", path, err)
	}
	if out.Status != wantStatus {
		t.Fatalf("%s HTTP %d status %d want %d (%s)", path, resp.StatusCode, out.Status, wantStatus, out.Data)
	}
	return out.Data
}

type wayBetTestList struct {
	GameID   int `json:"GameId"`
	Settings []struct {
		ID      int64           `json:"SettingId"`
		GameID  int             `json:"GameId"`
		Kind    int             `json:"WayBetId"`
		Money   string          `json:"BetMoney"`
		Profit  decimal.Decimal `json:"TodayProfitMoney"`
		Enabled bool            `json:"IsEnabled"`
	}
}

func wayBetListFixture(t *testing.T, raw []byte) wayBetTestList {
	t.Helper()
	var out wayBetTestList
	if err := json.Unmarshal(raw, &out); err != nil {
		t.Fatal(err)
	}
	return out
}

func TestWayBetPGHTTPFiveStrategiesLifecycle(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	parent := createBetChainAccount(t, tx, 2, 0, 0, "1000", "95")
	member := createBetChainAccount(t, tx, 11, parent, 2, "1000", "0")
	other := createBetTestAccount(t, tx, "100")
	p := &wayBetTestDraw{period: draw.Period{PeriodNo: "20261215003", PrevNo: "20261215002"}, nums: map[string][]int{
		"20261215002": {6, 2, 8, 4, 10, 3, 9, 1, 5, 7},
		"20261215001": {6, 2, 8, 4, 10, 3, 9, 1, 5, 7},
		"20261214480": {1, 4, 2, 5, 3, 6, 7, 8, 9, 10},
		"20261215003": {6, 2, 8, 4, 10, 3, 9, 1, 5, 7},
	}}
	s := newTestBetService(t, tx, p)
	s.SetClock(func() time.Time { return time.Date(2026, 12, 15, 11, 0, 0, 0, platformLocation) })
	router := gin.New()
	h := NewHandler(s, wayBetTestAuth{"owner": member, "other": other, "agent": parent})
	h.RegisterRoutes(router)
	h.RegisterWayBetRoutes(router)
	server := httptest.NewServer(router)
	defer server.Close()
	request := func(path string, game int, form url.Values, want int) json.RawMessage {
		return wayBetHTTP(t, server.URL, "owner", path, game, form, want)
	}
	for i, fields := range []string{
		`"Details":[{"Position":"1","BetOption":["11"]}],"MaxLoseMoney":"1"`,
		`"Details":[{"Position":"1","BetOption":["1"],"IsPositiveBet":"false"},{"Position":2,"BetOption":[]}]`,
		`"LengthType":"1","MinLength":"2","IsPositiveBet":true,"DoubleType":["5"]`,
		`"Position":"1","DrawResult":"6","BetOption":["13"]`,
		`"CarNo":"8","BetOption":["1"]`,
	} {
		out := request("/WayBet/Create"+wayBetKinds[i+1]+"/", 2001, url.Values{"data": {`{"MoneyBetList":"2","MoneyMode":"0",` + fields + `}`}}, 1)
		if string(out) != "null" {
			t.Fatalf("create returned %s", out)
		}
	}
	for _, unavailable := range []struct {
		familyGame, kind int
		payload          string
	}{
		{2102, 5, `{"MoneyBetList":"2","CarNo":1,"BetOption":[1]}`},
		{2202, 5, `{"MoneyBetList":"2","CarNo":1,"BetOption":[1]}`},
		{2300, 4, `{"MoneyBetList":"2","Position":1,"DrawResult":1300201,"BetOption":[1300202]}`},
		{2300, 5, `{"MoneyBetList":"2","CarNo":1,"BetOption":[1]}`},
	} {
		request("/WayBet/Create"+wayBetKinds[unavailable.kind], unavailable.familyGame, url.Values{"data": {unavailable.payload}}, 2)
	}
	list := func() wayBetTestList { return wayBetListFixture(t, request("/WayBet/List/?gameid=2001", 2202, nil, 1)) }
	rows := list()
	if len(rows.Settings) != 5 || rows.GameID != 2001 {
		t.Fatalf("list did not preserve game query/expected rows: %+v", rows)
	}
	ids := make([]int64, 0, 5)
	for i, row := range rows.Settings {
		if row.Kind != i+1 || row.GameID != 0 || row.Enabled || row.Money != "2" || !row.Profit.IsZero() {
			t.Fatalf("unexpected list row: %+v", row)
		}
		ids = append(ids, row.ID)
	}
	id := strconv.FormatInt(ids[0], 10)
	idForm := url.Values{"SettingIds": {`["` + id + `"]`}}
	wayBetHTTP(t, server.URL, "", "/WayBet/List", 2001, nil, 0)
	wayBetHTTP(t, server.URL, "agent", "/WayBet/List", 2001, nil, 0)
	wayBetHTTP(t, server.URL, "other", "/WayBet/Delete", 2001, idForm, 2)
	wayBetHTTP(t, server.URL, "other", "/WayBet/GetPositionDetail?id="+id, 2001, nil, 2)
	request("/WayBet/GetPositionDetail?id="+id, 2202, nil, 2)
	if data := request("/waybet/detail?GameId=2001&Id="+id, 2202, nil, 1); !strings.Contains(string(data), `"Content":"大"`) {
		t.Fatalf("unexpected display details: %s", data)
	}
	edit := request(fmt.Sprintf("/WayBet/GetDoubleDetail/?id=%d", ids[1]), 2001, nil, 1)
	if !strings.Contains(string(edit), `"IsPositiveBet":false`) || strings.Contains(string(edit), `"Position":2`) {
		t.Fatalf("double edit did not normalize PC form: %s", edit)
	}
	request("/WayBet/CreatePosition", 2202, url.Values{"data": {`{"MoneyBetList":"2","Details":[{"Position":1,"BetOption":[401201]},{"Position":1,"BetOption":[401120]}]}`}}, 1)
	request("/WayBet/CreateDraw", 2202, url.Values{"data": {`{"MoneyBetList":"2","Position":1,"DrawResult":120,"BetOption":[701]}`}}, 1)
	all := wayBetListFixture(t, request("/waybet/alllist", 0, nil, 1))
	if len(all.Settings) != 7 || all.Settings[5].GameID != 2202 || all.Settings[6].GameID != 2202 {
		t.Fatalf("cross-game list missing game identity: %+v", all)
	}
	kenoEdit := request(fmt.Sprintf("/WayBet/GetPositionDetail?id=%d", all.Settings[5].ID), 2202, nil, 1)
	if !strings.Contains(string(kenoEdit), `"Details":[{"Position":1,"BetOption":[401201,401120]}]`) {
		t.Fatal("Keno PC split rows were not consolidated on H5 edit readback")
	}
	kenoDraw := request(fmt.Sprintf("/WayBet/GetDrawDetail?id=%d", all.Settings[6].ID), 2202, nil, 1)
	if !strings.Contains(string(kenoDraw), `"DrawResult":401120,"BetOption":[401701]`) {
		t.Fatal("Keno PC suffix was not normalized for H5 edit readback")
	}
	allIDs, _ := json.Marshal(ids)
	request("/WayBet/SwitchRunStatus", 0, url.Values{"Status": {"1"}, "Data": {`{"2202":` + string(allIDs) + `}`}}, 2)
	request("/WayBet/SwitchRunStatus", 0, url.Values{"Status": {"1"}, "Data": {`{"2001":` + string(allIDs) + `}`}}, 1)

	for range 2 {
		if err := s.tickWayBets(ctx); err != nil {
			t.Fatal(err)
		}
	}
	readBets := func() []Bet {
		t.Helper()
		var bets []Bet
		if err := tx.Where("member_id = ?", member).Order("id").Find(&bets).Error; err != nil {
			t.Fatal(err)
		}
		return bets
	}
	bets := readBets()
	got := make([]int, 0, len(bets))
	for _, b := range bets {
		got = append(got, b.BetNo)
		if b.BetMoney.String() != "2" || b.SettleStatus != 0 || b.BetNoName == "" {
			t.Fatalf("unexpected auto bet: %+v", b)
		}
		var snapshots int64
		if err := tx.Model(&BetShare{}).Where("bet_id = ?", b.ID).Count(&snapshots).Error; err != nil || snapshots < 2 {
			t.Fatalf("incomplete share snapshot: %d, %v", snapshots, err)
		}
	}
	if want := []int{201201, 201202, 201301, 203101, 200302}; !reflect.DeepEqual(got, want) {
		t.Fatalf("generated %v, want %v", got, want)
	}
	var account accountMoneyRow
	if err := tx.Take(&account, "member_id = ?", member).Error; err != nil || account.Balance.String() != "990" {
		t.Fatalf("expected one debit per strategy: %s, %v", account.Balance, err)
	}
	var logs int64
	if err := tx.Model(&balanceLog{}).Where("member_id = ? AND change_type = 'bet'", member).Count(&logs).Error; err != nil || logs != 5 {
		t.Fatalf("wrong debit log count: %d, %v", logs, err)
	}
	for _, row := range list().Settings {
		if !row.Enabled || !row.Profit.IsZero() {
			t.Fatalf("enabled/unsettled projection: %+v", row)
		}
	}
	// The delete is to the plan, not to its still unsettled order.
	request("/WayBet/Delete/", 0, url.Values{"SettingIds": {fmt.Sprintf("[%d]", ids[4])}}, 1)
	request("/WayBet/SuspendOrRun", 2001, url.Values{"SettingIds": {fmt.Sprintf("[%d]", ids[1])}, "Status": {"0"}}, 1)
	if got := len(readBets()); got != 5 {
		t.Fatalf("stop/delete removed prior orders (%d left)", got)
	}
	settlement := NewSettlementService(tx, p, nil)
	settlement.SetClock(s.now)
	if n, err := settlement.SettleDue(ctx); err != nil || n != 5 {
		t.Fatalf("settled %d: %v", n, err)
	}
	settled := list()
	if len(settled.Settings) != 4 || settled.Settings[0].Profit.String() != "1.9827" ||
		!settled.Settings[1].Profit.IsNegative() || settled.Settings[1].Enabled {
		t.Fatalf("unexpected settled projection: %+v", settled)
	}
	for _, b := range readBets() {
		var n int64
		if err := tx.Model(&BetShareResult{}).Where("bet_id = ?", b.ID).Count(&n).Error; err != nil || n < 2 || b.SettleStatus != 1 {
			t.Fatalf("settlement did not write shares/status: %d %d %v", n, b.SettleStatus, err)
		}
	}
	request("/WayBet/UpdatePosition/", 2001, url.Values{"data": {`{"SettingId":"` + id + `","MoneyBetList":"4","Details":[{"Position":1,"BetOption":[11]}]}`}}, 1)
	if err := s.tickWayBets(ctx); err != nil || len(readBets()) != 5 {
		t.Fatalf("same-period edit repeated an order: %v", err)
	}
	afterEdit := list().Settings[0]
	if !afterEdit.Enabled || afterEdit.Money != "4" || !afterEdit.Profit.Equal(settled.Settings[0].Profit) {
		t.Fatalf("edit lost enabled state or linked profit: %+v", afterEdit)
	}
	p.period = draw.Period{PeriodNo: "20261215004", PrevNo: "20261215003"}
	if err := s.tickWayBets(ctx); err != nil {
		t.Fatal(err)
	}
	next := readBets()[5:]
	if len(next) != 2 || next[0].BetNo != 201201 || next[0].BetMoney.String() != "4" || next[1].BetNo != 201301 {
		t.Fatalf("next period should contain only position and draw plans: %+v", next)
	}
}

func TestWayBetPGConcurrentClaimAndRollback(t *testing.T) {
	db := betIntegrationDB(t)
	// Refuse durable test fixtures anywhere except an explicitly isolated S6 database.
	var name string
	if err := db.Raw("SELECT current_database()").Row().Scan(&name); err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(name, "daxin_s6_") {
		t.Skip("concurrent test requires its own disposable daxin_s6_* database")
	}
	ctx := context.Background()
	// Use cash for this committed fixture so credit reset tests in the same
	// disposable database do not pick it up.
	var member int64
	name = fmt.Sprintf("s6_concurrency_%d", time.Now().UnixNano())
	if err := db.Raw(`INSERT INTO accounts(account,nickname,member_level,money_type,balance)
		VALUES (?, ?, 11, 2, 100) RETURNING member_id`, name, name).Row().Scan(&member); err != nil {
		t.Fatal(err)
	}
	var row wayBetSetting
	raw := `{"MoneyBetList":"2","Details":[{"Position":1,"BetOption":[11]}]}`
	if err := db.Raw(`INSERT INTO waybet_settings(member_id,game_id,kind,enabled,config)
		VALUES (?,2001,1,true,?::jsonb) RETURNING id,member_id,game_id,kind,enabled,config,revision`, member, raw).Scan(&row).Error; err != nil {
		t.Fatal(err)
	}
	p := &wayBetTestDraw{period: draw.Period{PeriodNo: "20200101001"}}
	s := newTestBetService(t, db, p)
	c, err := decodeWayBet(row.Config)
	if err != nil {
		t.Fatal(err)
	}
	// Inject a fault at the last write, after the shared path has inserted the
	// order, snapshots and debit. A savepoint provides rollback-safe injection.
	tx := db.Begin()
	func() {
		defer tx.Rollback()
		if err := tx.Exec(fmt.Sprintf(`ALTER TABLE waybet_bets ADD CONSTRAINT s6_injected_link_failure CHECK (setting_id <> %d) NOT VALID`, row.ID)).Error; err != nil {
			t.Fatal(err)
		}
		inTx := newTestBetService(t, tx, p)
		if n, err := inTx.executeWayBet(ctx, row, &p.period, c, []int{201201}); err == nil || n != 0 {
			t.Fatalf("expected atomic link-write failure, got %d %v", n, err)
		}
		var count int64
		if err := tx.Model(&Bet{}).Where("member_id = ?", member).Count(&count).Error; err != nil || count != 0 {
			t.Fatalf("rollback leaked bets: %d %v", count, err)
		}
		var account accountMoneyRow
		if err := tx.Take(&account, "member_id = ?", member).Error; err != nil || account.Balance.String() != "100" {
			t.Fatalf("rollback leaked debit: %s %v", account.Balance, err)
		}
	}()
	var wg sync.WaitGroup
	type result struct {
		n   int
		err error
	}
	results := make(chan result, 8)
	for range cap(results) {
		wg.Add(1)
		go func() {
			defer wg.Done()
			n, err := s.executeWayBet(ctx, row, &p.period, c, []int{201201})
			results <- result{n, err}
		}()
	}
	wg.Wait()
	close(results)
	total := 0
	for r := range results {
		if r.err != nil {
			t.Fatal(r.err)
		}
		total += r.n
	}
	var account accountMoneyRow
	if err := db.Take(&account, "member_id = ?", member).Error; err != nil || total != 1 || account.Balance.String() != "98" {
		t.Fatalf("deduplication failed: %d placed, balance %s, %v", total, account.Balance, err)
	}
	// Leave the synthetic audit order intact, but disable its plan for reruns.
	if err := db.Model(&wayBetSetting{}).Where("id = ?", row.ID).Update("enabled", false).Error; err != nil {
		t.Fatal(err)
	}
	var order Bet
	if err := db.Take(&order, "member_id = ?", member).Error; err != nil {
		t.Fatal(err)
	}
	resultDraw := &draw.Result{GameID: 2001, PeriodNo: order.PeriodNo, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}}
	if _, err := NewSettlementService(db, p, nil).settleOne(ctx, order.ID, resultDraw); err != nil {
		t.Fatal(err)
	}
}

func TestWayBetPGSettledProgressIsPerBetNo(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	member := createBetTestAccount(t, tx, "1000")
	p := &wayBetTestDraw{period: draw.Period{}, nums: map[string][]int{}}
	s := newTestBetService(t, tx, p)
	s.SetClock(func() time.Time { return time.Date(2026, 12, 15, 11, 0, 0, 0, platformLocation) })
	settlement := NewSettlementService(tx, p, nil)
	settlement.SetClock(s.now)
	var row wayBetSetting
	raw := `{"MoneyBetList":"2,4,8","MoneyMode":1,"MoneyReturnMode":-1,"Details":[{"Position":1,"BetOption":[11,13]},{"Position":11,"BetOption":[11]}]}`
	if err := tx.Raw(`INSERT INTO waybet_settings(member_id,game_id,kind,enabled,config)
		VALUES (?,2001,1,true,?::jsonb) RETURNING id,member_id,game_id,kind,enabled,config,revision`, member, raw).Scan(&row).Error; err != nil {
		t.Fatal(err)
	}
	for i, tc := range []struct {
		nums []int
		want []string
	}{
		{[]int{8, 6, 1, 2, 3, 4, 5, 7, 9, 10}, []string{"2", "2", "2"}},
		{[]int{7, 4, 1, 2, 3, 5, 6, 8, 9, 10}, []string{"4", "2", "4"}},
		{[]int{3, 8, 1, 2, 4, 5, 6, 7, 9, 10}, []string{"8", "4", "4"}},
		{[]int{3, 5, 1, 2, 4, 6, 7, 8, 9, 10}, []string{"4", "8", "4"}},
	} {
		period := fmt.Sprintf("20261215%03d", i+1)
		p.period.PeriodNo = period
		if err := s.tickWayBets(ctx); err != nil {
			t.Fatal(err)
		}
		var orders []Bet
		if err := tx.Where("member_id = ? AND period_no = ?", member, period).Order("id").Find(&orders).Error; err != nil {
			t.Fatal(err)
		}
		var got []string
		for _, bet := range orders {
			got = append(got, bet.BetMoney.String())
		}
		if !reflect.DeepEqual(got, tc.want) {
			t.Fatalf("period %d stakes %v, want %v", i+1, got, tc.want)
		}
		p.nums[period] = tc.nums
		for _, b := range orders {
			res, err := p.Result(ctx, 2001, period)
			if err != nil {
				t.Fatal(err)
			}
			if _, err := settlement.settleOne(ctx, b.ID, res); err != nil {
				t.Fatal(err)
			}
		}
	}
}

func TestWayBetPGDelayedSettlementAndStopThreshold(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	ctx := context.Background()
	member := createBetTestAccount(t, tx, "100")
	p := &wayBetTestDraw{period: draw.Period{PeriodNo: "20261215001", IsClosed: true}}
	s := newTestBetService(t, tx, p)
	s.SetClock(func() time.Time { return time.Date(2026, 12, 15, 11, 0, 0, 0, platformLocation) })
	var row wayBetSetting
	raw := `{"MoneyBetList":"2,4","MoneyMode":2,"MoneyReturnMode":1,"MaxLoseMoney":"1.9827","Details":[{"Position":1,"BetOption":[11]}]}`
	if err := tx.Raw(`INSERT INTO waybet_settings(member_id,game_id,kind,enabled,config)
		VALUES (?,2001,1,true,?::jsonb) RETURNING id`, member, raw).Scan(&row).Error; err != nil {
		t.Fatal(err)
	}
	tick := func(want int) []Bet {
		t.Helper()
		if err := s.tickWayBets(ctx); err != nil {
			t.Fatal(err)
		}
		var bets []Bet
		if err := tx.Where("member_id = ?", member).Order("id").Find(&bets).Error; err != nil || len(bets) != want {
			t.Fatalf("wanted %d bets, got %d, %v", want, len(bets), err)
		}
		return bets
	}
	tick(0)
	p.period.IsClosed = false
	first := tick(1)[0]
	p.period.PeriodNo = "20261215002"
	if got := tick(2)[1].BetMoney.String(); got != "2" {
		t.Fatalf("unsettled result advanced stake to %s", got)
	}
	settler := NewSettlementService(tx, p, nil)
	settler.SetClock(s.now)
	if _, err := settler.settleOne(ctx, first.ID, &draw.Result{GameID: 2001, PeriodNo: first.PeriodNo,
		Numbers: []int{1, 6, 2, 3, 4, 5, 7, 8, 9, 10}}); err != nil {
		t.Fatal(err)
	}
	p.period.PeriodNo = "20261215003"
	tick(2)
	if err := tx.Take(&row, row.ID).Error; err != nil || row.Enabled {
		t.Fatalf("threshold did not stop plan: enabled=%v, %v", row.Enabled, err)
	}
}
