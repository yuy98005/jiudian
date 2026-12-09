package draw

import (
	"context"
	"reflect"
	"testing"
)

func TestDeterministicDrawNumbersMatchPythonBlueprint(t *testing.T) {
	cases := []struct {
		gameID   int
		periodNo string
		numbers  []int
		codes    string
	}{
		{2001, "20261209355", []int{5, 6, 3, 9, 1, 7, 2, 10, 4, 8}, "05,06,03,09,01,07,02,10,04,08"},
		{2002, "202612091001", []int{2, 6, 9, 7, 8, 5, 1, 10, 3, 4}, "02,06,09,07,08,05,01,10,03,04"},
		{2003, "20261209123", []int{4, 10, 9, 7, 6, 8, 3, 5, 2, 1}, "04,10,09,07,06,08,03,05,02,01"},
		{2102, "20261209355", []int{9, 3, 2, 5, 8}, "09,03,02,05,08"},
		{2103, "202612091001", []int{4, 8, 0, 8, 9}, "04,08,00,08,09"},
		{2202, "20261209355", []int{19, 13, 1, 17, 20, 7, 11, 4}, "19,13,01,17,20,07,11,04"},
		{2203, "202612091001", []int{1, 7, 20, 18, 14, 4, 15, 10}, "01,07,20,18,14,04,15,10"},
		{2300, "20261209355", []int{5, 1, 4}, "05,01,04"},
		{2301, "202612091001", []int{3, 3, 3}, "03,03,03"},
	}

	for _, tc := range cases {
		t.Run(tc.periodNo, func(t *testing.T) {
			result, err := NewLocal().FetchResult(context.Background(), tc.gameID, tc.periodNo)
			if err != nil {
				t.Fatalf("FetchResult: %v", err)
			}
			if !reflect.DeepEqual(result.Numbers, tc.numbers) {
				t.Fatalf("game %d period %s numbers=%v, want %v", tc.gameID, tc.periodNo, result.Numbers, tc.numbers)
			}
			if result.Codes != tc.codes {
				t.Fatalf("game %d period %s codes=%q, want %q", tc.gameID, tc.periodNo, result.Codes, tc.codes)
			}
			again, err := NewLocal().FetchResult(context.Background(), tc.gameID, tc.periodNo)
			if err != nil {
				t.Fatalf("FetchResult again: %v", err)
			}
			if !reflect.DeepEqual(again.Numbers, result.Numbers) || again.Codes != result.Codes {
				t.Fatalf("deterministic mismatch: first=%v/%q second=%v/%q", result.Numbers, result.Codes, again.Numbers, again.Codes)
			}
		})
	}
}

func TestDrawNumberGameTypeShape(t *testing.T) {
	for gameID, cfg := range gameCfgs {
		nums, err := deterministicDrawNumbers(gameID, "20261209001")
		if err != nil {
			t.Fatalf("game %d: %v", gameID, err)
		}
		switch cfg.GameType {
		case 1:
			if len(nums) != 10 {
				t.Fatalf("game %d len=%d, want 10", gameID, len(nums))
			}
			seen := map[int]bool{}
			for _, n := range nums {
				if n < 1 || n > 10 || seen[n] {
					t.Fatalf("game %d invalid racing number set %v", gameID, nums)
				}
				seen[n] = true
			}
		case 2:
			if len(nums) != 5 {
				t.Fatalf("game %d len=%d, want 5", gameID, len(nums))
			}
			for _, n := range nums {
				if n < 0 || n > 9 {
					t.Fatalf("game %d invalid ssq number set %v", gameID, nums)
				}
			}
		case 3:
			if len(nums) != 8 {
				t.Fatalf("game %d len=%d, want 8", gameID, len(nums))
			}
			seen := map[int]bool{}
			for _, n := range nums {
				if n < 1 || n > 20 || seen[n] {
					t.Fatalf("game %d invalid keno number set %v", gameID, nums)
				}
				seen[n] = true
			}
		case 4:
			if len(nums) != 3 {
				t.Fatalf("game %d len=%d, want 3", gameID, len(nums))
			}
			for _, n := range nums {
				if n < 1 || n > 6 {
					t.Fatalf("game %d invalid dice number set %v", gameID, nums)
				}
			}
		}
	}
}
