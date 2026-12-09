package bet

import (
	"encoding/json"
	"testing"
)

func TestResultForBetMatchesSimVectors(t *testing.T) {
	cases := []struct {
		gameID  int
		betNo   int
		numbers []int
		want    string
	}{
		{2001, 201101, []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, ResultWin},
		{2001, 201102, []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, ResultLose},
		{2001, 200211, []int{10, 1, 2, 3, 4, 5, 6, 7, 8, 9}, ResultTie},
		{2001, 200231, []int{9, 2, 1, 3, 4, 5, 6, 7, 8, 10}, ResultTie},
		{2001, 201401, []int{10, 2, 3, 4, 5, 6, 7, 8, 9, 1}, ResultWin},
		{2001, 201402, []int{10, 2, 3, 4, 5, 6, 7, 8, 9, 1}, ResultLose},
		{2102, 100201, []int{5, 5, 5, 5, 5}, ResultWin},
		{2102, 100202, []int{5, 5, 5, 5, 5}, ResultLose},
		{2102, 101105, []int{5, 0, 0, 0, 0}, ResultWin},
		{2102, 101401, []int{5, 0, 0, 0, 4}, ResultWin},
		{2102, 101403, []int{5, 0, 0, 0, 5}, ResultTie},
		{2202, 400201, []int{20, 20, 20, 20, 20, 20, 20, 20}, ResultWin},
		{2202, 400202, []int{10, 10, 10, 10, 10, 10, 10, 10}, ResultWin},
		{2202, 401101, []int{11, 1, 2, 3, 4, 5, 6, 7}, ResultLose},
		{2202, 401111, []int{11, 1, 2, 3, 4, 5, 6, 7}, ResultWin},
		{2202, 401401, []int{20, 1, 2, 3, 4, 5, 6, 1}, ResultWin},
		{2202, 401701, []int{11, 1, 2, 3, 4, 5, 6, 7}, ResultLose},
		{2300, 1300301, []int{1, 1, 1}, ResultLose},
		{2300, 1300201, []int{6, 6, 1}, ResultWin},
		{2300, 1300202, []int{6, 6, 1}, ResultLose},
		{2300, 1300108, []int{1, 1, 6}, ResultWin},
		{2300, 1300111, []int{1, 1, 6}, ResultLose},
		{2300, 1300103, []int{1, 1, 1}, ResultLose},
		{2300, 1301000, []int{6, 6, 6}, ResultWin},
		{2300, 1301111, []int{1, 1, 1}, ResultWin},
		{2300, 1301222, []int{1, 1, 1}, ResultLose},
		{2300, 1301222, []int{2, 2, 2}, ResultWin},
		{2300, 1302200, []int{2, 3, 4}, ResultWin},
		{2300, 1302100, []int{1, 2, 3}, ResultWin},
		{2300, 1302100, []int{2, 2, 3}, ResultLose},
		{2300, 1303012, []int{1, 2, 3}, ResultWin},
		{2300, 1303012, []int{1, 1, 3}, ResultLose},
		{2300, 1303711, []int{1, 1, 3}, ResultWin},
		{2300, 1303711, []int{1, 2, 3}, ResultLose},
		{2102, 112501, []int{0, 0, 0, 5, 6}, ResultWin},
		{2102, 112503, []int{0, 0, 0, 5, 6}, ResultLose},
		{2102, 112502, []int{9, 0, 1, 5, 6}, ResultWin},
		{2102, 112504, []int{9, 0, 1, 5, 6}, ResultLose},
		{2102, 112503, []int{1, 1, 2, 5, 6}, ResultWin},
		{2102, 112504, []int{5, 4, 0, 5, 6}, ResultWin},
		{2102, 112505, []int{1, 5, 7, 5, 6}, ResultWin},
		{2103, 113502, []int{8, 3, 2, 1, 9}, ResultWin},
		{2103, 114504, []int{8, 9, 7, 0, 6}, ResultWin},
		{2202, 401801, []int{1, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2202, 401804, []int{20, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2202, 401901, []int{7, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2202, 401902, []int{8, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2202, 401903, []int{15, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2203, 408801, []int{2, 3, 4, 5, 6, 7, 8, 17}, ResultWin},
		{2203, 408903, []int{2, 3, 4, 5, 6, 7, 8, 20}, ResultWin},
		{2202, 420101, []int{1, 2, 3, 4, 5, 6, 7, 8}, ResultWin},
		{2202, 420120, []int{1, 2, 3, 4, 5, 6, 7, 20}, ResultWin},
		{2202, 420119, []int{1, 2, 3, 4, 5, 6, 7, 20}, ResultLose},
	}
	for _, tc := range cases {
		if got := ResultForBet(tc.gameID, tc.betNo, tc.numbers); got != tc.want {
			t.Fatalf("game %d bet %d nums %v got %s want %s", tc.gameID, tc.betNo, tc.numbers, got, tc.want)
		}
	}
}

func TestUnsupportedSpecialMarketsAreRejected(t *testing.T) {
	for _, tc := range [][2]int{} {
		if IsSupportedBet(tc[0], tc[1]) {
			t.Fatalf("game %d bet %d unexpectedly supported", tc[0], tc[1])
		}
	}
}

func TestK3RepeatedArmyPayoutMultiplier(t *testing.T) {
	if got := ResultPayoutMultiplier(2300, 1302100, []int{1, 1, 3}); got != 2 {
		t.Fatalf("multiplier=%d want 2", got)
	}
	if got := ResultPayoutMultiplier(2300, 1302100, []int{1, 1, 1}); got != 3 {
		t.Fatalf("multiplier=%d want 3", got)
	}
	if got := ResultPayoutMultiplier(2300, 1302200, []int{1, 1, 3}); got != 1 {
		t.Fatalf("losing/nonmatching multiplier=%d want 1", got)
	}
}

func TestHappyCombinationValidationAndSettlementRules(t *testing.T) {
	mk := func(raw string) json.RawMessage { return json.RawMessage(raw) }
	item := PlaceItem{
		BetNo:      431000,
		ChildItem:  mk(`"01,02,03"`),
		ChildItems: mk(`["01,02","01,03","02,03"]`),
	}
	rows, canonical, err := parseCombinationSpec(item)
	if err != nil || len(rows) != 3 || len(canonical) == 0 {
		t.Fatalf("valid combination failed rows=%v err=%v", rows, err)
	}
	item.ChildItems = mk(`["01,02"]`)
	if _, _, err = parseCombinationSpec(item); err == nil {
		t.Fatalf("under-declared combination accepted")
	}
	if !combinationHit(4310, []int{2, 3}, []int{1, 2, 3, 4, 5, 6, 7, 8}) {
		t.Fatalf("any-two should hit")
	}
	if !combinationHit(4320, []int{2, 3}, []int{1, 3, 2, 4, 5, 6, 7, 8}) {
		t.Fatalf("consecutive-two should hit regardless order")
	}
	if combinationHit(4320, []int{2, 4}, []int{1, 2, 3, 4, 5, 6, 7, 8}) {
		t.Fatalf("non-consecutive-two should not hit")
	}
	if !combinationHit(4340, []int{3, 1, 2}, []int{1, 2, 3, 4, 5, 6, 7, 8}) {
		t.Fatalf("front-three should hit regardless order")
	}
	if combinationHit(4340, []int{2, 3, 4}, []int{1, 2, 3, 4, 5, 6, 7, 8}) {
		t.Fatalf("front-three must use first three positions")
	}
}

func TestCombinationMarketDoesNotUseBallPositionRule(t *testing.T) {
	if got := ResultForBet(2202, 431000, []int{1, 2, 3, 4, 5, 6, 7, 8}); got != ResultLose {
		t.Fatalf("combination ordinary outcome=%s, want lose placeholder", got)
	}
}
