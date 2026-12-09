package bet

import "daxin-server/internal/draw"

const (
	ResultWin  = "win"
	ResultLose = "lose"
	ResultTie  = "tie"
)

func k3MarketType(betNo int) int {
	if betNo >= 1300104 && betNo <= 1300117 {
		return 13001
	}
	if betNo == 1300201 || betNo == 1300202 {
		return 13002
	}
	if betNo == 1300301 || betNo == 1300302 {
		return 13003
	}
	if betNo == 1301000 {
		return 13010
	}
	for _, n := range []int{1301111, 1301222, 1301333, 1301444, 1301555, 1301666} {
		if betNo == n {
			return 13011
		}
	}
	if betNo >= 1302100 && betNo <= 1302600 && betNo%100 == 0 {
		return 13021
	}
	if betNo >= 1303012 && betNo <= 1303056 {
		return 13030
	}
	for _, n := range []int{1303711, 1303722, 1303733, 1303744, 1303755, 1303766} {
		if betNo == n {
			return 13037
		}
	}
	return betNo / 100
}

// IsSupportedBet 标记当前后端能按 sim 蓝本证据正确结算的标准盘口。
// 组合、连码、鱼虾蟹、三五组合等特色盘口证据不足，必须拒绝下注，不能假结算。
func IsSupportedBet(gameID, betNo int) bool {
	gameType, ok := draw.GameType(gameID)
	if !ok {
		return false
	}
	head := betNo / 1000
	grp := (betNo / 100) % 10
	mt := betNo / 100
	switch gameType {
	case 1:
		if head == 200 {
			return grp >= 1 && grp <= 3
		}
		pos := head - 201
		if pos < 0 || pos >= 10 {
			return false
		}
		if grp >= 1 && grp <= 3 {
			return true
		}
		return grp == 4 && pos < 5
	case 2:
		if mt == 1002 || mt == 1003 || mt == 1125 || mt == 1135 || mt == 1145 {
			return true
		}
		posGroup := mt/10 - 100
		kind := mt % 10
		if posGroup < 1 || posGroup > 5 {
			return false
		}
		if kind >= 1 && kind <= 3 {
			return true
		}
		return kind == 4 && posGroup == 1
	case 3:
		if mt == 4002 || mt == 4003 || mt == 4006 || mt == 4201 || isCombinationMarket(mt) {
			return true
		}
		posGroup := mt/10 - 400
		kind := mt % 10
		if posGroup < 1 || posGroup > 8 {
			return false
		}
		if kind >= 1 && kind <= 3 || kind >= 6 && kind <= 9 {
			return true
		}
		return kind == 4 && posGroup <= 4
	case 4:
		mt = k3MarketType(betNo)
		return mt == 13001 || mt == 13002 || mt == 13003 || mt == 13010 || mt == 13011 || mt == 13021 || mt == 13030 || mt == 13037
	default:
		return false
	}
}

// threePatternType 按真实游戏规则判定三码形态：
// 1豹子 > 2顺子 > 3对子 > 4半顺 > 5杂六。9/0/1 视为相连。
func threePatternType(a, b, c int) int {
	if a == b && b == c {
		return 1
	}
	vals := [3]int{a, b, c}
	unique := map[int]bool{a: true, b: true, c: true}
	if len(unique) == 3 {
		for start := 0; start < 10; start++ {
			if unique[start%10] && unique[(start+1)%10] && unique[(start+2)%10] {
				return 2
			}
		}
	}
	if len(unique) == 2 {
		return 3
	}
	adjacent := func(x, y int) bool {
		d := x - y
		if d < 0 {
			d = -d
		}
		return d == 1 || d == 9
	}
	if adjacent(vals[0], vals[1]) || adjacent(vals[1], vals[2]) || adjacent(vals[0], vals[2]) {
		return 4
	}
	return 5
}

// ResultForBet 按 sim.betno_result/_betno_result_typed 判定 win/lose/tie。
func ResultForBet(gameID, betNo int, numbers []int) string {
	gameType, ok := draw.GameType(gameID)
	if !ok || !IsSupportedBet(gameID, betNo) {
		return ResultLose
	}
	head := betNo / 1000
	grp := (betNo / 100) % 10
	tail := betNo % 100
	mt := betNo / 100

	switch gameType {
	case 1:
		if len(numbers) < 10 {
			return ResultLose
		}
		if head == 200 {
			total := numbers[0] + numbers[1]
			if grp == 1 {
				if total == tail {
					return ResultWin
				}
				return ResultLose
			}
			if total == 11 && (grp == 2 || grp == 3) {
				return ResultTie
			}
			if grp == 2 {
				if (tail == 1 && total > 11) || (tail == 2 && total < 11) {
					return ResultWin
				}
				return ResultLose
			}
			if grp == 3 {
				if (tail == 1 && total%2 == 1) || (tail == 2 && total%2 == 0) {
					return ResultWin
				}
				return ResultLose
			}
			return ResultLose
		}
		pos := head - 201
		n := numbers[pos]
		switch grp {
		case 1:
			if n == tail {
				return ResultWin
			}
		case 2:
			if (tail == 1 && n >= 6) || (tail == 2 && n <= 5) {
				return ResultWin
			}
		case 3:
			if (tail == 1 && n%2 == 1) || (tail == 2 && n%2 == 0) {
				return ResultWin
			}
		case 4:
			if pos < 5 {
				dragon := numbers[pos] > numbers[9-pos]
				if (tail == 1 && dragon) || (tail == 2 && !dragon) {
					return ResultWin
				}
			}
		}
		return ResultLose
	case 2:
		if len(numbers) < 5 {
			return ResultLose
		}
		if mt == 1002 {
			if (tail == 1 && sum(numbers[:5]) >= 23) || (tail == 2 && sum(numbers[:5]) < 23) {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 1003 {
			if (tail == 1 && sum(numbers[:5])%2 == 1) || (tail == 2 && sum(numbers[:5])%2 == 0) {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 1125 || mt == 1135 || mt == 1145 {
			start := 0
			if mt == 1135 {
				start = 1
			} else if mt == 1145 {
				start = 2
			}
			if threePatternType(numbers[start], numbers[start+1], numbers[start+2]) == tail {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 1125 || mt == 1135 || mt == 1145 {
			start := 0
			if mt == 1135 {
				start = 1
			} else if mt == 1145 {
				start = 2
			}
			if threePatternType(numbers[start], numbers[start+1], numbers[start+2]) == tail {
				return ResultWin
			}
			return ResultLose
		}
		posGroup := mt/10 - 100
		kind := mt % 10
		n := numbers[posGroup-1]
		switch kind {
		case 1:
			if n == tail {
				return ResultWin
			}
		case 2:
			if (tail == 1 && n >= 5) || (tail == 2 && n < 5) {
				return ResultWin
			}
		case 3:
			if (tail == 1 && n%2 == 1) || (tail == 2 && n%2 == 0) {
				return ResultWin
			}
		case 4:
			a, b := numbers[0], numbers[4]
			if a == b {
				if tail == 3 {
					return ResultTie
				}
				return ResultLose
			}
			if (tail == 1 && a > b) || (tail == 2 && a < b) {
				return ResultWin
			}
		}
		return ResultLose
	case 3:
		if len(numbers) < 8 {
			return ResultLose
		}
		if mt == 4201 {
			for _, n := range numbers[:8] {
				if n == tail {
					return ResultWin
				}
			}
			return ResultLose
		}
		if isCombinationMarket(mt) {
			// 连码不由普通单式盘口决定输赢；settlement 会按 ChildItems 逐组合统计命中数。
			return ResultLose
		}
		if mt == 4002 || mt == 4003 || mt == 4006 {
			total := sum(numbers[:8])
			switch mt {
			case 4002:
				if total == 84 {
					return ResultTie
				}
				if (tail == 1 && total > 84) || (tail == 2 && total < 84) {
					return ResultWin
				}
			case 4003:
				if (tail == 1 && total%2 == 1) || (tail == 2 && total%2 == 0) {
					return ResultWin
				}
			case 4006:
				if (tail == 1 && total%10 >= 5) || (tail == 2 && total%10 < 5) {
					return ResultWin
				}
			}
			return ResultLose
		}
		posGroup := mt/10 - 400
		kind := mt % 10
		n := numbers[posGroup-1]
		switch kind {
		case 1:
			if n == tail {
				return ResultWin
			}
		case 2:
			if (tail == 1 && n >= 11) || (tail == 2 && n < 11) {
				return ResultWin
			}
		case 3:
			if (tail == 1 && n%2 == 1) || (tail == 2 && n%2 == 0) {
				return ResultWin
			}
		case 4:
			a, b := numbers[posGroup-1], numbers[8-posGroup]
			if a == b {
				return ResultTie
			}
			if (tail == 1 && a > b) || (tail == 2 && a < b) {
				return ResultWin
			}
		case 6:
			if (tail == 1 && n%10 >= 5) || (tail == 2 && n%10 < 5) {
				return ResultWin
			}
		case 7:
			he := (n/10 + n%10) % 2
			if (tail == 1 && he == 1) || (tail == 2 && he == 0) {
				return ResultWin
			}
		case 8:
			// 方位：东/南/西/北分别对应 01,05,...17 / 02,...18 / 03,...19 / 04,...20。
			if tail >= 1 && tail <= 4 && n >= tail && (n-tail)%4 == 0 {
				return ResultWin
			}
		case 9:
			// 中发白：中=01-07，发=08-14，白=15-20。
			if (tail == 1 && n >= 1 && n <= 7) || (tail == 2 && n >= 8 && n <= 14) || (tail == 3 && n >= 15 && n <= 20) {
				return ResultWin
			}
		}
		return ResultLose
	case 4:
		mt = k3MarketType(betNo)
		if len(numbers) < 3 {
			return ResultLose
		}
		a, b, c := numbers[0], numbers[1], numbers[2]
		total := a + b + c
		triple := a == b && b == c
		if mt == 13001 {
			// 规则原文：三粒骰子平面点数相同，通吃 4-17 点各注。
			if !triple && total == tail {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13002 {
			if !triple && ((tail == 1 && total >= 11) || (tail == 2 && total < 11)) {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13003 {
			if !triple && ((tail == 1 && total%2 == 1) || (tail == 2 && total%2 == 0)) {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13010 {
			if triple {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13011 {
			if triple && a == betNo%10 {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13021 {
			face := (betNo / 100) % 10
			if a == face || b == face || c == face {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13030 {
			x, y := tail/10, tail%10
			present := func(v int) bool { return a == v || b == v || c == v }
			if x != y && present(x) && present(y) {
				return ResultWin
			}
			return ResultLose
		}
		if mt == 13037 {
			face := betNo % 10
			count := 0
			for _, n := range numbers[:3] {
				if n == face {
					count++
				}
			}
			if count >= 2 {
				return ResultWin
			}
			return ResultLose
		}
		return ResultLose
	default:
		return ResultLose
	}
}

// ResultPayoutMultiplier 返回中奖派彩倍数。普通盘口为 1；
// 快三三军/鱼虾蟹规则明确“所选号码重复开出，派彩将倍增”，按出现次数计。
func ResultPayoutMultiplier(gameID, betNo int, numbers []int) int {
	if ResultForBet(gameID, betNo, numbers) != ResultWin {
		return 1
	}
	gameType, ok := draw.GameType(gameID)
	if !ok || gameType != 4 || k3MarketType(betNo) != 13021 || len(numbers) < 3 {
		return 1
	}
	face := (betNo / 100) % 10
	count := 0
	for _, n := range numbers[:3] {
		if n == face {
			count++
		}
	}
	if count < 1 {
		return 1
	}
	return count
}

func sum(nums []int) int {
	total := 0
	for _, n := range nums {
		total += n
	}
	return total
}
