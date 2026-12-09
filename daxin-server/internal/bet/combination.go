package bet

import (
	"encoding/json"
	"fmt"
	"sort"
	"strconv"
	"strings"
)

func isCombinationMarket(marketTypeID int) bool {
	return marketTypeID >= 4310 && marketTypeID <= 4360 && marketTypeID%10 == 0
}

func combinationPick(marketTypeID int) int {
	switch marketTypeID {
	case 4310, 4320:
		return 2
	case 4330, 4340:
		return 3
	case 4350:
		return 4
	case 4360:
		return 5
	default:
		return 0
	}
}

func parseNumberList(raw json.RawMessage) ([]int, error) {
	text := strings.TrimSpace(string(raw))
	if text == "" || text == "null" {
		return nil, fmt.Errorf("empty")
	}
	var values []any
	if strings.HasPrefix(text, "[") {
		if err := json.Unmarshal(raw, &values); err != nil {
			return nil, err
		}
	} else {
		var encoded string
		if strings.HasPrefix(text, "\"") {
			if err := json.Unmarshal(raw, &encoded); err != nil {
				return nil, err
			}
		} else {
			encoded = text
		}
		values = make([]any, 0)
		for _, part := range strings.Split(encoded, ",") {
			part = strings.TrimSpace(part)
			if part != "" {
				values = append(values, part)
			}
		}
	}
	out := make([]int, 0, len(values))
	for _, value := range values {
		var n int
		switch v := value.(type) {
		case string:
			var err error
			n, err = strconv.Atoi(strings.TrimSpace(v))
			if err != nil {
				return nil, err
			}
		case float64:
			n = int(v)
			if float64(n) != v {
				return nil, fmt.Errorf("invalid number")
			}
		case json.Number:
			parsed, err := strconv.Atoi(v.String())
			if err != nil {
				return nil, err
			}
			n = parsed
		default:
			return nil, fmt.Errorf("invalid number")
		}
		if n < 1 || n > 20 {
			return nil, fmt.Errorf("number out of range")
		}
		out = append(out, n)
	}
	return out, nil
}

func combinations(pool []int, pick int) [][]int {
	out := [][]int{}
	var walk func(start int, cur []int)
	walk = func(start int, cur []int) {
		if len(cur) == pick {
			row := append([]int(nil), cur...)
			out = append(out, row)
			return
		}
		for i := start; i < len(pool); i++ {
			walk(i+1, append(cur, pool[i]))
		}
	}
	walk(0, nil)
	return out
}

func canonicalCombo(nums []int) string {
	row := append([]int(nil), nums...)
	sort.Ints(row)
	parts := make([]string, len(row))
	for i, n := range row {
		parts[i] = strconv.Itoa(n)
	}
	return strings.Join(parts, ",")
}

func validDistinctPool(pool []int) bool {
	seen := map[int]bool{}
	for _, n := range pool {
		if seen[n] {
			return false
		}
		seen[n] = true
	}
	return true
}

// parseCombinationSpec 校验快乐彩连码。子注必须由后端按 ChildItem 选号池重新展开，
// 不接受前端少传 ChildItems 导致少扣款。
func parseCombinationSpec(item PlaceItem) ([]string, json.RawMessage, error) {
	pool, err := parseNumberList(item.ChildItem)
	if err != nil {
		return nil, nil, fmt.Errorf("连码选号格式错误")
	}
	sort.Ints(pool)
	pick := combinationPick(item.BetNo / 100)
	if pick == 0 {
		return nil, nil, fmt.Errorf("非连码玩法")
	}
	if len(pool) < pick || len(pool) > 10 || !validDistinctPool(pool) {
		return nil, nil, fmt.Errorf("连码选号数量错误")
	}
	expectedRows := combinations(pool, pick)
	expected := make([]string, len(expectedRows))
	for i, row := range expectedRows {
		expected[i] = canonicalCombo(row)
	}
	if !hasCombinationPayload(item.ChildItems) {
		return nil, nil, fmt.Errorf("连码子注不能为空")
	}
	var rawItems []any
	if err := json.Unmarshal(item.ChildItems, &rawItems); err != nil {
		return nil, nil, fmt.Errorf("连码子注格式错误")
	}
	actual := make([]string, 0, len(rawItems))
	for _, raw := range rawItems {
		encoded, err := json.Marshal(raw)
		if err != nil {
			return nil, nil, fmt.Errorf("连码子注格式错误")
		}
		nums, err := parseNumberList(encoded)
		if err != nil || len(nums) != pick || !validDistinctPool(nums) {
			return nil, nil, fmt.Errorf("连码子注号码错误")
		}
		actual = append(actual, canonicalCombo(nums))
	}
	sort.Strings(expected)
	sort.Strings(actual)
	if len(expected) != len(actual) {
		return nil, nil, fmt.Errorf("连码注数不一致")
	}
	for i := range expected {
		if expected[i] != actual[i] {
			return nil, nil, fmt.Errorf("连码注数不一致")
		}
	}
	canonical, _ := json.Marshal(actual)
	return actual, canonical, nil
}

func combinationWinCount(marketTypeID int, items json.RawMessage, numbers []int) int {
	var rows []string
	if err := json.Unmarshal(items, &rows); err != nil || len(rows) == 0 || len(numbers) < 8 {
		return 0
	}
	pick := combinationPick(marketTypeID)
	if pick == 0 {
		return 0
	}
	wins := 0
	for _, row := range rows {
		nums, err := parseNumberList(json.RawMessage(strconv.Quote(row)))
		if err != nil || len(nums) != pick {
			continue
		}
		if combinationHit(marketTypeID, nums, numbers[:8]) {
			wins++
		}
	}
	return wins
}

func combinationHit(marketTypeID int, combo, drawn []int) bool {
	containsAll := func(pool []int) bool {
		for _, want := range combo {
			found := false
			for _, n := range pool {
				if n == want {
					found = true
					break
				}
			}
			if !found {
				return false
			}
		}
		return true
	}
	sameSet := func(a, b []int) bool {
		if len(a) != len(b) {
			return false
		}
		aa := canonicalCombo(a)
		bb := canonicalCombo(b)
		return aa == bb
	}
	switch marketTypeID {
	case 4310, 4330, 4350, 4360: // 任选二/三/四/五：任意位置相符，顺序不限。
		return containsAll(drawn)
	case 4320: // 选二连组：按开奖顺序出现的两个连续位置，顺序不限。
		for i := 0; i+1 < len(drawn); i++ {
			if sameSet(combo, drawn[i:i+2]) {
				return true
			}
		}
	case 4340: // 选三前组：开奖顺序前三个连续位置，顺序不限。
		return sameSet(combo, drawn[:3])
	}
	return false
}
