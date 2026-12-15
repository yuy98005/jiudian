package bet

import (
	"reflect"
	"testing"
)

func TestWayBetTemplateTargets(t *testing.T) {
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	s := &Service{odds: catalog}
	race := []int{6, 1, 8, 2, 10, 3, 9, 4, 5, 7}
	keno := []int{20, 3, 5, 4, 1, 2, 8, 9}
	ssc := []int{0, 2, 3, 4, 5}
	k3 := []int{3, 4, 6}
	for _, tc := range []struct {
		name       string
		game, f, k int
		fields     string
		history    [][]int
		want       []int
	}{
		{"racing position", 2001, 1, 1, `"Details":[{"Position":"1","BetOption":["11","11","6"]}]`, nil, []int{201201, 201106}},
		{"racing total", 2002, 1, 1, `"Details":[{"Position":11,"BetOption":[11,13]}]`, nil, []int{200201, 200301}},
		{"double PC unchecked rows and reverse", 2001, 1, 2, `"Details":[{"Position":"1","BetOption":["1"],"IsPositiveBet":"false"},{"Position":"2","BetOption":[]}]`, [][]int{race}, []int{201202}},
		{"dragon exact and reverse", 2001, 1, 3, `"LengthType":"1","MinLength":"2","DoubleType":["3"],"IsBetSame":"0"`, [][]int{race, race, {10, 5, 2, 4, 3, 9, 8, 7, 6, 1}}, []int{201401, 203402, 205402}},
		{"racing draw trigger", 2001, 1, 4, `"Position":1,"DrawResult":6,"BetOption":[13]`, [][]int{race}, []int{201301}},
		{"racing track", 2001, 1, 5, `"CarNo":"8","BetOption":["1","4","7"]`, [][]int{race}, []int{203101, 203104, 203107}},
		{"ssc ball zero and total", 2102, 2, 1, `"Details":[{"Position":1,"BetOption":[0,17]},{"Position":6,"BetOption":[12]}]`, nil, []int{101100, 101403, 100202}},
		{"ssc follow sum", 2103, 2, 2, `"Details":[{"Position":"6","BetOption":[1],"IsPositiveBet":true}]`, [][]int{ssc}, []int{100202}},
		{"ssc draw condition zero", 2102, 2, 4, `"Position":"1","DrawResult":"0","BetOption":["11"]`, [][]int{ssc}, []int{101201}},
		{"keno multiple same-position rows and total", 2202, 3, 1, `"Details":[{"Position":"1","BetOption":["401201"]},{"Position":1,"BetOption":[401120]},{"Position":"0","BetOption":["400601"]}]`, nil, []int{401201, 401120, 400601}},
		{"keno total tail reverse", 2203, 3, 2, `"Details":[{"Position":0,"BetOption":[4],"IsPositiveBet":"false"}]`, [][]int{keno}, []int{400601}},
		{"keno draw full and PC suffix", 2202, 3, 4, `"Position":"1","DrawResult":"401120","BetOption":["701",401202]`, [][]int{keno}, []int{401701, 401202}},
		{"keno draw nonmatch", 2202, 3, 4, `"Position":1,"DrawResult":119,"BetOption":[401202]`, [][]int{keno}, []int{}},
		{"k3 position", 2300, 4, 1, `"Details":[{"Position":1,"BetOption":[1300201]},{"Position":2,"BetOption":[1300117]},{"Position":6,"BetOption":[1303711]}]`, nil, []int{1300201, 1300117, 1303711}},
		{"k3 follows", 2301, 4, 2, `"Details":[{"Position":1,"BetOption":[1,2],"IsPositiveBet":"true"}]`, [][]int{k3}, []int{1300201, 1300301}},
		{"k3 no winning side on triple", 2300, 4, 2, `"Details":[{"Position":1,"BetOption":[1,2],"IsPositiveBet":true}]`, [][]int{{5, 5, 5}}, []int{}},
		{"k3 dragon follow cap", 2300, 4, 3, `"LengthType":2,"MinLength":2,"MaxFollowCount":"1","DoubleType":[1],"IsPositiveBet":true`, [][]int{k3, k3, k3}, []int{}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg, err := decodeWayBet([]byte(`{"SettingId":"","MoneyBetList":"2","MoneyMode":"0","MaxWinMoney":"0",` + tc.fields + `}`))
			if err != nil {
				t.Fatal(err)
			}
			if err := s.validateWayBet(tc.game, tc.f, tc.k, &cfg); err != nil {
				t.Fatal(err)
			}
			if got := wayTargets(tc.game, tc.f, tc.k, cfg, tc.history); !reflect.DeepEqual(got, tc.want) {
				t.Fatalf("targets = %v, want %v", got, tc.want)
			}
			for _, bn := range tc.want {
				if _, ok := catalog.Lookup(tc.game, bn); !ok {
					t.Fatalf("nonexistent target %d", bn)
				}
				if name := wayBetOrderName(tc.f, bn); name == "" {
					t.Fatal("missing order name")
				}
			}
		})
	}
}

func TestWayBetLadderRules(t *testing.T) {
	for _, tc := range []struct {
		name        string
		mode, reset wayInt
		outcomes    []string
		want        []int
	}{
		{"wins up, ties hold, loss down", 1, -1, []string{ResultWin, ResultWin, ResultWin, ResultTie, ResultLose, ResultLose}, []int{1, 2, 2, 2, 1, 0}},
		{"losses up, win resets", 2, 1, []string{ResultLose, ResultLose, ResultTie, ResultWin}, []int{1, 2, 2, 0}},
		{"fixed", 0, 1, []string{ResultWin, ResultLose, ResultTie}, []int{0, 0, 0}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			step := 0
			for i, result := range tc.outcomes {
				step = wayNextStep(step, 3, tc.mode, tc.reset, result)
				if step != tc.want[i] {
					t.Fatalf("result %d: got step %d, want %d", i, step, tc.want[i])
				}
			}
		})
	}
	for _, input := range []string{"", "1", "2,2", "2,1", "2.001", "2,,4", "2,NaN"} {
		if _, err := (wayBetConfig{MoneyMode: 1, MoneyBetList: input}).ladder(); err == nil {
			t.Errorf("accepted malformed ladder: %q", input)
		}
	}
}
