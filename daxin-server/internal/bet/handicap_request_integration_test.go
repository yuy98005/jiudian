package bet

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

// TestRequestHandicapDoesNotOverrideAccountPlate 证明请求盘不能覆盖账户当前盘。
// 账户盘是 accounts.handicap_id。Quote、Quotes 和 Place 都按这个盘计价。
func TestRequestHandicapDoesNotOverrideAccountPlate(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	gin.SetMode(gin.TestMode)

	const game, betNo = 2001, 201201
	group, err := lookupSettingGroup(tx, game, betNo)
	if err != nil || group == nil {
		t.Fatalf("setting group: %+v err=%v", group, err)
	}
	if err := tx.Exec(`DELETE FROM game_odds_overrides WHERE game_id = ? AND bet_no = ?`, game, betNo).Error; err != nil {
		t.Fatal(err)
	}
	plate := func(handicapID int) (decimal.Decimal, decimal.Decimal) {
		t.Helper()
		row, err := loadMatrixRow(tx, game, group.SettingMarketID, handicapID)
		if err != nil || row == nil {
			t.Fatalf("matrix handicap %d: %+v err=%v", handicapID, row, err)
		}
		return row.AOdds.Add(row.Gap), row.FullWater
	}
	odds1, _ := plate(1)
	odds2, _ := plate(2)
	odds3, _ := plate(3)
	if odds1.Equal(odds2) || odds2.Equal(odds3) || odds1.Equal(odds3) {
		t.Fatalf("plates do not differ: %s %s %s", odds1, odds2, odds3)
	}
	water1 := decimal.RequireFromString("0.111")
	water2 := decimal.RequireFromString("2.222")
	water3 := decimal.RequireFromString("3.333")

	periodNo := "20260105001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: game, PeriodNo: periodNo}}
	svc := newTestBetService(t, tx, provider)
	memberA := createBetTestAccount(t, tx, "100")
	memberC := createBetTestAccount(t, tx, "100")
	if err := tx.Model(&accountMoneyRow{}).Where("member_id = ?", memberA).Update("handicap_id", 1).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Model(&accountMoneyRow{}).Where("member_id = ?", memberC).Update("handicap_id", 3).Error; err != nil {
		t.Fatal(err)
	}
	for _, row := range []struct {
		member   int64
		handicap int
		water    decimal.Decimal
	}{
		{memberA, 1, water1}, {memberA, 2, water2}, {memberA, 3, water3},
		{memberC, 1, water1}, {memberC, 2, water2}, {memberC, 3, water3},
	} {
		if err := tx.Exec(`INSERT INTO account_water (member_id, game_id, setting_market_id, handicap_id, water_rate)
			VALUES (?, ?, ?, ?, ?)`, row.member, game, group.SettingMarketID, row.handicap, row.water).Error; err != nil {
			t.Fatal(err)
		}
	}

	router := gin.New()
	NewHandler(svc, followTestAuth{"plateA": memberA, "plateC": memberC}).RegisterRoutes(router)
	quote := func(token string, requested int) QuoteData {
		t.Helper()
		path := fmt.Sprintf("/api/bet/quote?game_id=%d&bet_no=%d&handicap_id=%d", game, betNo, requested)
		request := httptest.NewRequest(http.MethodGet, path, nil)
		if token != "" {
			request.Header.Set("Authorization", "Bearer "+token)
		}
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, request)
		var body struct {
			Status int             `json:"Status"`
			Data   json.RawMessage `json:"Data"`
		}
		if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil || body.Status != 1 {
			t.Fatalf("quote token=%s requested=%d status=%d body=%s err=%v", token, requested, rec.Code, rec.Body.String(), err)
		}
		var data QuoteData
		if err := json.Unmarshal(body.Data, &data); err != nil {
			t.Fatalf("quote data: %s err=%v", body.Data, err)
		}
		return data
	}
	assertQuote := func(token string, requested, wantHandicap int, wantOdds decimal.Decimal) {
		t.Helper()
		got := quote(token, requested)
		if got.HandicapID != wantHandicap || !got.Odds.Equal(wantOdds) {
			t.Fatalf("token=%s requested=%d handicap=%d odds=%s want handicap=%d odds=%s",
				token, requested, got.HandicapID, got.Odds, wantHandicap, wantOdds)
		}
	}
	assertQuote("plateA", 2, 1, odds1)
	assertQuote("plateC", 2, 3, odds3)
	assertQuote("", 2, 1, odds1)

	quotesReq := httptest.NewRequest(http.MethodGet, fmt.Sprintf("/api/bet/quotes?game_id=%d&HandicapId=2", game), nil)
	quotesReq.Header.Set("Authorization", "Bearer plateA")
	quotesRec := httptest.NewRecorder()
	router.ServeHTTP(quotesRec, quotesReq)
	var quotesBody struct {
		Status int             `json:"Status"`
		Data   json.RawMessage `json:"Data"`
	}
	if err := json.Unmarshal(quotesRec.Body.Bytes(), &quotesBody); err != nil || quotesBody.Status != 1 {
		t.Fatalf("quotes status=%d body=%s err=%v", quotesRec.Code, quotesRec.Body.String(), err)
	}
	var quotes QuotesData
	if err := json.Unmarshal(quotesBody.Data, &quotes); err != nil {
		t.Fatal(err)
	}
	if quotes.HandicapID != 1 {
		t.Fatalf("quotes handicap=%d want 1", quotes.HandicapID)
	}
	var quotedOdds decimal.Decimal
	found := false
	for _, row := range quotes.Rows {
		if row.BetNo == betNo {
			quotedOdds = row.Odds
			found = true
		}
	}
	if !found || !quotedOdds.Equal(odds1) {
		t.Fatalf("quotes row found=%v odds=%s want %s", found, quotedOdds, odds1)
	}

	place := func(member int64, odds decimal.Decimal, wantHandicap int) {
		t.Helper()
		out, err := svc.Place(context.Background(), member, PlaceRequest{
			GameID: game, PeriodNo: periodNo,
			BetItems: []PlaceItem{{
				BetNo: betNo, Odds: odds, BetMoney: decimal.RequireFromString("2"), HandicapID: 2,
			}},
		})
		if err != nil || out == nil || out.Status != 1 || out.Data == nil || len(out.Data.BetItems) != 1 {
			t.Fatalf("place member=%d outcome=%+v err=%v", member, out, err)
		}
		item := out.Data.BetItems[0]
		if out.Data.HandicapID != wantHandicap || item.Status != 1 || !item.Odds.Equal(odds) {
			t.Fatalf("place member=%d priced the request plate: responseHandicap=%d status=%d reason=%s odds=%s",
				member, out.Data.HandicapID, item.Status, item.FailReason, item.Odds)
		}
	}
	place(memberA, odds1, 1)
	place(memberC, odds3, 3)

	var bets []Bet
	if err := tx.Where("member_id IN ?", []int64{memberA, memberC}).Order("member_id").Find(&bets).Error; err != nil {
		t.Fatal(err)
	}
	if len(bets) != 2 {
		t.Fatalf("bets=%d", len(bets))
	}
	byMember := map[int64]Bet{}
	for _, row := range bets {
		byMember[row.MemberID] = row
	}
	if byMember[memberA].HandicapID != 1 || !byMember[memberA].Odds.Equal(odds1) || !byMember[memberA].WaterRate.Equal(water1) {
		t.Fatalf("A bet handicap=%d odds=%s water=%s", byMember[memberA].HandicapID, byMember[memberA].Odds, byMember[memberA].WaterRate)
	}
	if byMember[memberC].HandicapID != 3 || !byMember[memberC].Odds.Equal(odds3) || !byMember[memberC].WaterRate.Equal(water3) {
		t.Fatalf("C bet handicap=%d odds=%s water=%s", byMember[memberC].HandicapID, byMember[memberC].Odds, byMember[memberC].WaterRate)
	}
	// Phase 2 exercises the account pointer directly. The sim bridge is separate.
	if err := tx.Exec(`INSERT INTO account_water (member_id, game_id, setting_market_id, handicap_id, water_rate)
		SELECT ?, ?, ?, h, h * 0.1 FROM generate_series(4,9) AS h`, memberA, game, group.SettingMarketID).Error; err != nil {
		t.Fatal(err)
	}
	archive := func() string {
		t.Helper()
		var values string
		if err := tx.Raw(`SELECT string_agg(concat_ws('/', handicap_id, water_rate, gap, full_water), ',' ORDER BY handicap_id)
			FROM account_water JOIN odds_matrix USING(game_id, setting_market_id, handicap_id)
			WHERE member_id = ? AND game_id = ? AND setting_market_id = ?`, memberA, game, group.SettingMarketID).Scan(&values).Error; err != nil {
			t.Fatal(err)
		}
		return values
	}
	before := archive()
	for _, h := range []int{3, 1} {
		if err := tx.Model(&accountMoneyRow{}).Where("member_id = ?", memberA).Update("handicap_id", h).Error; err != nil {
			t.Fatal(err)
		}
		odds, _ := plate(h)
		place(memberA, odds, h)
	}
	var history []Bet
	if err := tx.Where("member_id = ?", memberA).Order("id").Find(&history).Error; err != nil {
		t.Fatal(err)
	}
	if len(history) != 3 || len(strings.Split(before, ",")) != 9 || archive() != before {
		t.Fatalf("history=%d water/matrix before=%s after=%s", len(history), before, archive())
	}
	for i, h := range []int{1, 3, 1} {
		odds, _ := plate(h)
		want := []decimal.Decimal{water1, water3, water1}[i]
		if history[i].HandicapID != h || !history[i].Odds.Equal(odds) || !history[i].WaterRate.Equal(want) {
			t.Fatalf("unexpected snapshot at %d", i)
		}
	}

}

// TestDoBetIgnoresIllegalItemHandicap 覆盖复验的 8 例：账户盘 3、缺省、0、10，
// 注单项 HandicapId 为 2.5 或 "abc" 时不能在进 Place 前被解码拒绝。
func TestDoBetIgnoresIllegalItemHandicap(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	gin.SetMode(gin.TestMode)

	const game, betNo = 2002, 201201
	group, err := lookupSettingGroup(tx, game, betNo)
	if err != nil || group == nil {
		t.Fatalf("setting group: %+v err=%v", group, err)
	}
	if err := tx.Exec(`DELETE FROM game_odds_overrides WHERE game_id = ? AND bet_no = ?`, game, betNo).Error; err != nil {
		t.Fatal(err)
	}
	plateOdds := func(handicapID int) decimal.Decimal {
		t.Helper()
		row, err := loadMatrixRow(tx, game, group.SettingMarketID, handicapID)
		if err != nil || row == nil {
			t.Fatalf("matrix handicap %d: %+v err=%v", handicapID, row, err)
		}
		return row.AOdds.Add(row.Gap)
	}
	odds1 := plateOdds(1)
	odds3 := plateOdds(3)
	water1 := decimal.RequireFromString("0.111")
	water2 := decimal.RequireFromString("2.222")
	water3 := decimal.RequireFromString("3.333")
	periodNo := "20260105001"
	svc := newTestBetService(t, tx, &fakeDrawProvider{period: &draw.Period{GameID: game, PeriodNo: periodNo}})

	type accountCase struct {
		name  string
		set   *int
		want  int
		odds  decimal.Decimal
		water decimal.Decimal
	}
	three := 3
	zero := 0
	ten := 10
	cases := []accountCase{
		{name: "3", set: &three, want: 3, odds: odds3, water: water3},
		{name: "default", want: 1, odds: odds1, water: water1},
		{name: "0", set: &zero, want: 1, odds: odds1, water: water1},
		{name: "10", set: &ten, want: 1, odds: odds1, water: water1},
	}
	tokens := map[string]int64{}
	for _, item := range cases {
		memberID := createBetTestAccount(t, tx, "500")
		if item.set != nil {
			if err := tx.Model(&accountMoneyRow{}).Where("member_id = ?", memberID).
				Update("handicap_id", *item.set).Error; err != nil {
				t.Fatal(err)
			}
		}
		for _, water := range []struct {
			handicap int
			rate     decimal.Decimal
		}{{1, water1}, {2, water2}, {3, water3}} {
			if err := tx.Exec(`INSERT INTO account_water (member_id, game_id, setting_market_id, handicap_id, water_rate)
				VALUES (?, ?, ?, ?, ?)`, memberID, game, group.SettingMarketID, water.handicap, water.rate).Error; err != nil {
				t.Fatal(err)
			}
		}
		tokens[item.name] = memberID
	}
	router := gin.New()
	NewHandler(svc, followTestAuth{
		"plate3": tokens["3"], "plateDefault": tokens["default"],
		"plate0": tokens["0"], "plate10": tokens["10"],
	}).RegisterRoutes(router)
	tokenOf := map[string]string{"3": "plate3", "default": "plateDefault", "0": "plate0", "10": "plate10"}
	call := func(token, body string) (int, []byte) {
		t.Helper()
		req := httptest.NewRequest(http.MethodPost, "/api/bet/do", strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer "+token)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		return rec.Code, rec.Body.Bytes()
	}
	controlBody := fmt.Sprintf(`{"GameId":%d,"PeriodNo":"%s","BetItems":[{"BetNo":"abc","Odds":%s,"BetMoney":2,"HandicapId":1}]}`,
		game, periodNo, odds1.String())
	_, controlRaw := call("plateDefault", controlBody)
	var control struct {
		Status  int
		Message string
	}
	if err := json.Unmarshal(controlRaw, &control); err != nil || control.Status != 0 || control.Message != "投注参数错误" {
		t.Fatalf("bad betNo must stay rejected: %s", controlRaw)
	}
	moneyBody := fmt.Sprintf(`{"GameId":%d,"PeriodNo":"%s","BetItems":[{"BetNo":%d,"Odds":%s,"BetMoney":"abc","HandicapId":1}]}`,
		game, periodNo, betNo, odds1.String())
	_, moneyRaw := call("plateDefault", moneyBody)
	control = struct {
		Status  int
		Message string
	}{}
	if err := json.Unmarshal(moneyRaw, &control); err != nil || control.Status != 0 || control.Message != "投注参数错误" {
		t.Fatalf("bad bet money must stay rejected: %s", moneyRaw)
	}

	for _, item := range cases {
		for _, rawHandicap := range []string{"2.5", `"abc"`} {
			item := item
			rawHandicap := rawHandicap
			t.Run(item.name+"/"+rawHandicap, func(t *testing.T) {
				body := fmt.Sprintf(`{"GameId":%d,"PeriodNo":"%s","BetItems":[{"BetNo":%d,"Odds":%s,"BetMoney":2,"HandicapId":%s}]}`,
					game, periodNo, betNo, item.odds.String(), rawHandicap)
				_, raw := call(tokenOf[item.name], body)
				var out struct {
					Status  int
					Message string
					Data    struct {
						HandicapID int `json:"HandicapId"`
						BetItems   []PlaceItemResult
					}
				}
				if err := json.Unmarshal(raw, &out); err != nil {
					t.Fatal(err)
				}
				if out.Status != 1 || out.Data.HandicapID != item.want || len(out.Data.BetItems) != 1 ||
					out.Data.BetItems[0].Status != 1 || !out.Data.BetItems[0].Odds.Equal(item.odds) {
					t.Fatalf("status=%d message=%s handicap=%d body=%s", out.Status, out.Message, out.Data.HandicapID, raw)
				}
				var stored Bet
				if err := tx.Where("member_id = ? AND id = ?", tokens[item.name], out.Data.BetItems[0].BetID).First(&stored).Error; err != nil {
					t.Fatal(err)
				}
				if stored.HandicapID != item.want || !stored.Odds.Equal(item.odds) || !stored.WaterRate.Equal(item.water) {
					t.Fatalf("stored handicap=%d odds=%s water=%s", stored.HandicapID, stored.Odds, stored.WaterRate)
				}
			})
		}
	}
}
