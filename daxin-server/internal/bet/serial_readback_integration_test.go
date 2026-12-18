package bet

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"testing"

	"daxin-server/internal/auth"
	"daxin-server/internal/draw"
	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

// Exercise the actual Go ledger separately from the PC/sim HTTP contract.
func TestSerialReadback(t *testing.T) {
	db := betIntegrationDB(t)
	for _, game := range []int{2202, 2203} {
		for _, tc := range []struct {
			no, size, count, hits int
			pool                  []int
		}{
			{431000, 2, 6, 3, []int{1, 2, 3, 9}},
			{432000, 2, 6, 2, []int{1, 2, 3, 9}},
			{433000, 3, 10, 4, []int{1, 2, 3, 4, 9}},
			{434000, 3, 4, 1, []int{1, 2, 3, 4}},
			{435000, 4, 15, 5, []int{1, 2, 3, 4, 5, 9}},
			{436000, 5, 21, 6, []int{1, 2, 3, 4, 5, 6, 9}},
		} {
			t.Run(fmt.Sprintf("%d/%d", game, tc.no), func(t *testing.T) {
				tx := db.Begin()
				defer tx.Rollback()
				member := createBetTestAccount(t, tx, "50000")
				var account accountMoneyRow
				if err := tx.Where("member_id = ?", member).First(&account).Error; err != nil {
					t.Fatal(err)
				}
				const period = "20200101001"
				provider := &fakeDrawProvider{period: &draw.Period{GameID: game, PeriodNo: period}}
				svc := newTestBetService(t, tx, provider)
				quote, ok, err := resolveDealOdds(tx, svc.odds, game, tc.no, 1)
				if err != nil || !ok {
					t.Fatalf("quote: %v", err)
				}
				pool, _ := json.Marshal(tc.pool)
				groups, _ := json.Marshal(combinations(tc.pool, tc.size))
				unit := decimal.NewFromInt(10)
				ctx := context.Background()
				placed, err := svc.Place(ctx, member, PlaceRequest{GameID: game, PeriodNo: period, BetItems: []PlaceItem{
					{BetNo: tc.no, Odds: quote.Odds, BetMoney: unit, ChildItem: pool, ChildItems: groups},
				}})
				if err != nil {
					t.Fatal(err)
				}
				if placed.Status != 1 || len(placed.Data.BetItems) != 1 || placed.Data.BetItems[0].Status != 1 {
					t.Fatal("placement rejected")
				}
				id := placed.Data.BetItems[0].BetID
				total := unit.Mul(decimal.NewFromInt(int64(tc.count)))
				router := gin.New()
				NewHandler(svc, auth.NewHandler(nil, cwJWTSecret)).RegisterRoutes(router)
				jwt := cwMintToken(t, member)
				name := map[int]string{431000: "任选二", 432000: "任选二连组", 433000: "任选三", 434000: "选三前组", 435000: "任选四", 436000: "任选五"}[tc.no]
				const token = "synthetic"
				NewMemberLedgerHandler(tx, token).RegisterRoutes(router)
				read := func(path string) map[string]any {
					t.Helper()
					req := httptest.NewRequest("GET", "/api/internal/member/ledger/"+path+"account="+account.Account, nil)
					req.Header.Set("X-Admin-Token", token)
					rec := httptest.NewRecorder()
					router.ServeHTTP(rec, req)
					var body struct {
						Status int
						Data   map[string]any
					}
					if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil || body.Status != 1 {
						t.Fatalf("ledger %d %v", rec.Code, err)
					}
					return body.Data
				}
				open := read("open?")["Rows"].([]any)
				if len(open) != 1 {
					t.Fatal("expected one open ticket")
				}
				parent := open[0].(map[string]any)
				if parent["BetNoName"] != name || parent["IsSerial"] != float64(1) || parent["BetNo"] != float64(tc.no) || parent["TotalMoney"] != total.InexactFloat64() {
					t.Fatal("open serial mismatch")
				}
				check := func(status int) {
					t.Helper()
					list := read(fmt.Sprintf("detail?date=%s&settle_status=%d&", businessDate(svc.now()), status))["DataList"].([]any)
					row := list[0].(map[string]any)
					if row["BetNoName"] != name || row["BetNo"] != float64(tc.no) || row["IsSerial"] != float64(1) || row["PackageCount"] != float64(0) || row["BetMoney"] != total.InexactFloat64() {
						t.Fatal("history serial mismatch")
					}
					data := readSerial(t, router, jwt, fmt.Sprintf("betId=%d&gameId=%d&periodNo=%s", id, game, period), 1)
					if data["BetNoName"] != name || data["BetCount"] != float64(tc.count) || data["TotalMoney"] != total.InexactFloat64() || data["ChildItem"] != canonicalCombo(tc.pool) {
						t.Fatal("serial details mismatch")
					}
					children := data["ChildDatas"].([]any)
					if len(children) != tc.count {
						t.Fatal("child count")
					}
					for i, child := range children {
						c := child.(map[string]any)
						if c["BetNoName"] != name || c["BetMoney"] != unit.InexactFloat64() || c["Odds"] != quote.Odds.InexactFloat64() || c["ChildItem"] != placed.Data.BetItems[0].ChildItems.([]string)[i] {
							t.Fatal("child mismatch")
						}
					}
				}
				check(0)
				result := &draw.Result{GameID: game, PeriodNo: period, Numbers: []int{3, 1, 2, 4, 5, 6, 7, 8}}
				if _, err := NewSettlementService(tx, provider, nil).settleOne(ctx, id, result); err != nil {
					t.Fatal(err)
				}
				check(1)
				var row Bet
				if err := tx.First(&row, id).Error; err != nil {
					t.Fatal(err)
				}
				payout := unit.Mul(row.Odds).Mul(decimal.NewFromInt(int64(tc.hits)))
				water := total.Mul(row.WaterRate).Div(decimal.NewFromInt(100))
				net := payout.Sub(total).Add(water)
				if row.UnitCount != tc.count || !row.Odds.Equal(quote.Odds) || !row.ResultMoney.Equal(payout) || !row.WaterMoney.Equal(water) || !row.NetProfitMoney.Equal(net) {
					t.Fatal("settled amounts mismatch")
				}
				list := read("detail?date=" + businessDate(row.CreatedAt) + "&")["DataList"].([]any)
				if len(list) != 3 {
					t.Fatal("expected detail, subtotal and total")
				}
				for _, v := range list {
					item := v.(map[string]any)
					if item["BetMoney"] != total.InexactFloat64() || item["MemberProfitMoney"] != net.InexactFloat64() {
						t.Fatal("history totals mismatch")
					}
				}
				detail := list[0].(map[string]any)
				t.Logf("game=%d no=%d name=%v total=%s odds=%s waterRate=%s payout=%s water=%s net=%s historyBetNo=%v historySerial=%v", game, tc.no, parent["BetNoName"], total, row.Odds, row.WaterRate, payout, water, net, detail["BetNo"], detail["IsSerial"])
			})
		}
	}
}

func readSerial(t *testing.T, router *gin.Engine, jwt, query string, want int) map[string]any {
	t.Helper()
	req := httptest.NewRequest("GET", "/App/GetBetChildList?"+query, nil)
	if jwt != "" {
		req.Header.Set("Authorization", "Bearer "+jwt)
	}
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	var body struct {
		Status int
		Data   any
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil || body.Status != want || (want == 0 && rec.Code != 401) || (want != 0 && rec.Code != 200) {
		t.Fatalf("child status %d / %d, want %d", rec.Code, body.Status, want)
	}
	if want == 2 && body.Data != "未找到连码注单" {
		t.Fatal("unexpected failure payload")
	}
	data, _ := body.Data.(map[string]any)
	return data
}

func TestSerialTicketScope(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	member := createBetTestAccount(t, tx, "500")
	jwt := cwMintToken(t, member)
	other := cwMintToken(t, createBetTestAccount(t, tx, "500"))
	router := gin.New()
	NewHandler(&Service{db: tx}, auth.NewHandler(nil, cwJWTSecret)).RegisterRoutes(router)
	var id int64
	for _, group := range []string{"1,2", "7,8"} {
		if err := tx.Raw(`INSERT INTO bets(member_id,game_id,period_no,bet_no,market_type_id,odds,bet_money,total_money,combination_items)
 VALUES (?,2202,'123',431000,4310,6,10,10,?) RETURNING id`, member, `["`+group+`"]`).Scan(&id).Error; err != nil {
			t.Fatal(err)
		}
		query := fmt.Sprintf("betId=%d&gameId=2202&periodNo=123", id)
		if readSerial(t, router, jwt, query, 1)["ChildItem"] != group {
			t.Fatal("wrong ticket")
		}
		readSerial(t, router, other, query, 2)
		readSerial(t, router, "", query, 0)
		readSerial(t, router, jwt, query+"4", 2)
		readSerial(t, router, jwt, query+"&betId=1", 2)
		readSerial(t, router, jwt, fmt.Sprintf("betId=%d&gameId=2203&periodNo=123", id), 2)
	}
	query := fmt.Sprintf("betId=%d&gameId=2202&periodNo=123", id)
	// A matching numeric ID alone cannot override the signed account name.
	mismatch := gin.New()
	NewHandler(&Service{db: tx}, bridgeParserStub{memberID: member, name: "unrelated", ok: true}).RegisterRoutes(mismatch)
	req := httptest.NewRequest("GET", "/App/GetBetChildList?"+query, nil)
	req.Header.Set("Cookie", "daxin_go_session=synthetic")
	rec := httptest.NewRecorder()
	mismatch.ServeHTTP(rec, req)
	var denied struct{ Status int }
	if json.Unmarshal(rec.Body.Bytes(), &denied) != nil || denied.Status != 2 {
		t.Fatal("bridge identity mismatch")
	}

	req = httptest.NewRequest("GET", "/api/bet/history", nil)
	req.Header.Set("Authorization", "Bearer "+jwt)
	rec = httptest.NewRecorder()
	router.ServeHTTP(rec, req)
	var history struct {
		Data []struct {
			BetNo, IsSerial int
			BetNoName       string
		}
	}
	if json.Unmarshal(rec.Body.Bytes(), &history) != nil || len(history.Data) != 2 {
		t.Fatal("native history")
	}
	for _, item := range history.Data {
		if item.BetNo != 431000 || item.IsSerial != 1 || item.BetNoName != "任选二" {
			t.Fatal("native history fields")
		}
	}
	for _, set := range []string{"bet_status=0", "bet_status=1,settle_status=2", "settle_status=1,combination_items='[]'"} {
		if err := tx.Exec("UPDATE bets SET "+set+" WHERE id=?", id).Error; err != nil {
			t.Fatal(err)
		}
		readSerial(t, router, jwt, query, 2)
	}
	if err := tx.Exec(`UPDATE bets SET combination_items='["7,8"]' WHERE id=?`, id).Error; err != nil {
		t.Fatal(err)
	}
	readSerial(t, router, jwt, query, 1)
	for _, set := range []string{"is_disabled=true", "is_disabled=false,is_locked=true", "is_locked=false,member_level=10"} {
		if err := tx.Exec("UPDATE accounts SET "+set+" WHERE member_id=?", member).Error; err != nil {
			t.Fatal(err)
		}
		readSerial(t, router, jwt, query, 2)
	}
}

func TestSerialLegacySnapshots(t *testing.T) {
	row := Bet{GameID: 2203, BetNo: 431000, MarketTypeID: 4310, BetStatus: 1, SettleStatus: 1, UnitCount: 3,
		BetMoney: decimal.NewFromInt(10), TotalMoney: decimal.NewFromInt(30), Odds: decimal.NewFromInt(6),
		ProfitMoney: decimal.NewFromInt(30), NetProfitMoney: decimal.RequireFromString("32.58"), ResultStatus: "赢"}
	for _, raw := range []string{"", "null", "[]", `["1,2"]`, `["1,2","2,1","2,3"]`, `["1,2","2,3","1,4"]`, `["1,2","1,3","2,21"]`, `["1,2","2,3","1,,3"]`, `["1,2","1,3","2,2"]`} {
		row.CombinationItems = json.RawMessage(raw)
		got := ledgerRow(row)
		if got.IsSerial != 0 || got.PackageCount != 0 || got.BetNoName != "任选二" || !got.MemberProfit.Equal(row.NetProfitMoney) || !got.MemberResultMoney.Equal(row.ProfitMoney) || got.ResultStatus != "赢" || !got.BetMoney.Equal(row.TotalMoney) {
			t.Fatalf("incorrect legacy result for %q", raw)
		}
	}
	row.CombinationItems = json.RawMessage(`["1,2","1,3","2,3"]`)
	if ledgerRow(row).IsSerial != 1 {
		t.Fatal("complete stored groups")
	}
	row.TotalMoney = decimal.NewFromInt(10)
	if ledgerRow(row).IsSerial != 0 {
		t.Fatal("unit/total mismatch")
	}
	row.TotalMoney = decimal.NewFromInt(30)
	row.BetNo, row.BetNoName = 400201, "普通单"
	if got := ledgerRow(row); got.IsSerial != 0 || got.PackageCount != 0 || got.BetNoName != "普通单" {
		t.Fatal("ordinary ticket treated as serial")
	}
}
