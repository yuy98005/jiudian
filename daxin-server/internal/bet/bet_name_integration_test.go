package bet

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
	"time"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
)

func TestManualAndWayBetSelectionNamesBeforeAndAfterSettlement(t *testing.T) {
	for _, tc := range []struct {
		game, betNo, option int
		odds, name          string
		drawNumbers         []int
	}{
		{2001, 201201, 11, "1.9827", "冠军 大", []int{6, 2, 8, 4, 10, 3, 9, 1, 5, 7}},
		{2300, 1300201, 1300201, "1.9829", "总和 大", []int{6, 5, 2}},
	} {
		t.Run(fmt.Sprint(tc.game), func(t *testing.T) {
			tx := betIntegrationDB(t).Begin()
			defer tx.Rollback()
			ctx := context.Background()
			parent := createBetChainAccount(t, tx, 2, 0, 0, "1000", "95")
			member := createBetChainAccount(t, tx, 11, parent, 2, "1000", "0")
			var account accountMoneyRow
			if err := tx.Where("member_id = ?", member).Take(&account).Error; err != nil {
				t.Fatal(err)
			}
			const period = "20261215003"
			p := &wayBetTestDraw{period: draw.Period{PeriodNo: period}, nums: map[string][]int{period: tc.drawNumbers}}
			s := newTestBetService(t, tx, p)
			s.SetClock(func() time.Time { return time.Date(2026, 12, 15, 11, 0, 0, 0, platformLocation) })
			router := gin.New()
			h := NewHandler(s, wayBetTestAuth{"owner": member})
			h.RegisterRoutes(router)
			h.RegisterWayBetRoutes(router)
			NewMemberLedgerHandler(tx, "ledger-test").RegisterRoutes(router)
			server := httptest.NewServer(router)
			defer server.Close()
			request := func(path string, form url.Values) json.RawMessage {
				return wayBetHTTP(t, server.URL, "owner", path, tc.game, form, 1)
			}

			request("/WayBet/CreatePosition", url.Values{"data": {fmt.Sprintf(
				`{"MoneyBetList":"2","Details":[{"Position":1,"BetOption":[%d]}]}`, tc.option)}})
			plans := wayBetListFixture(t, request(fmt.Sprintf("/WayBet/List?gameid=%d", tc.game), nil)).Settings
			if len(plans) != 1 {
				t.Fatalf("expected one WayBet plan, got %d", len(plans))
			}
			request(fmt.Sprintf("/WayBet/SuspendOrRun?gameid=%d", tc.game),
				url.Values{"SettingIds": {fmt.Sprintf("[%d]", plans[0].ID)}, "Status": {"1"}})
			if err := s.tickWayBets(ctx); err != nil {
				t.Fatal(err)
			}
			var autoID uint64
			if err := tx.Table("waybet_bets").Select("bet_id").Where("setting_id = ?", plans[0].ID).Row().Scan(&autoID); err != nil {
				t.Fatal(err)
			}

			var placed PlaceData
			data := request(fmt.Sprintf("/Bet/DoBet?game_id=%d", tc.game), url.Values{"betParams": {fmt.Sprintf(
				`{"periodNo":%q,"betItems":[{"betNo":%d,"odds":%s,"betMoney":2}]}`, period, tc.betNo, tc.odds)}})
			if err := json.Unmarshal(data, &placed); err != nil || len(placed.BetItems) != 1 || placed.BetItems[0].BetID == 0 {
				t.Fatalf("manual placement failed: %s (%v)", data, err)
			}
			manualID := placed.BetItems[0].BetID
			var bets []Bet
			if err := tx.Where("id IN ?", []uint64{autoID, manualID}).Find(&bets).Error; err != nil || len(bets) != 2 {
				t.Fatalf("read manual/WayBet rows: %d (%v)", len(bets), err)
			}
			for _, b := range bets {
				if b.BetNo != tc.betNo || b.BetNoName != tc.name || b.PeriodNo != period {
					t.Errorf("bet %d: got %d %q (%s), want %d %q (%s)", b.ID, b.BetNo, b.BetNoName, b.PeriodNo, tc.betNo, tc.name, period)
				}
			}

			checkProjection := func(path, key string, settled int) {
				t.Helper()
				req := httptest.NewRequest(http.MethodGet, fmt.Sprintf("%saccount=%s&game_id=%d", path,
					url.QueryEscape(account.Account), tc.game), nil)
				req.Header.Set("X-Admin-Token", "ledger-test")
				w := httptest.NewRecorder()
				router.ServeHTTP(w, req)
				var envelope wayBetTestResponse
				if err := json.Unmarshal(w.Body.Bytes(), &envelope); err != nil || w.Code != 200 || envelope.Status != 1 {
					t.Fatalf("ledger HTTP %d: %s (%v)", w.Code, w.Body, err)
				}
				var fields map[string]json.RawMessage
				if err := json.Unmarshal(envelope.Data, &fields); err != nil {
					t.Fatal(err)
				}
				var rows []struct {
					BetID        uint64 `json:"BetId"`
					BetNoName    string
					SettleStatus int
				}
				if err := json.Unmarshal(fields[key], &rows); err != nil {
					t.Fatalf("missing ledger %s: %v", key, err)
				}
				names := map[uint64]string{}
				for _, row := range rows {
					if row.BetID != 0 && row.SettleStatus == settled {
						names[row.BetID] = row.BetNoName
					}
				}
				if len(names) != 2 || names[autoID] != tc.name || names[manualID] != tc.name {
					t.Errorf("%s: automatic %d and manual %d should both be %q, got %v", key, autoID, manualID, tc.name, names)
				}
			}
			checkProjection("/api/internal/member/ledger/open?", "Rows", 0)
			settlement := NewSettlementService(tx, p, nil)
			settlement.SetClock(s.now)
			if n, err := settlement.SettleDue(ctx); err != nil || n != 2 {
				t.Fatalf("settled %d bets: %v", n, err)
			}
			checkProjection("/api/internal/member/ledger/detail?date=2026-12-15&settle_status=1&", "DataList", 1)
		})
	}
}
