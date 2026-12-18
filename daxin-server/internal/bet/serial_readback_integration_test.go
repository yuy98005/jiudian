package bet

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"testing"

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
				if parent["IsSerial"] != float64(1) || parent["BetNo"] != float64(tc.no) || parent["TotalMoney"] != total.InexactFloat64() {
					t.Fatal("open serial mismatch")
				}
				result := &draw.Result{GameID: game, PeriodNo: period, Numbers: []int{3, 1, 2, 4, 5, 6, 7, 8}}
				if _, err := NewSettlementService(tx, provider, nil).settleOne(ctx, id, result); err != nil {
					t.Fatal(err)
				}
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
