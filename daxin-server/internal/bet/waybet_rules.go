package bet

import (
	"encoding/json"
	"fmt"
	"strconv"
	"strings"

	"github.com/shopspring/decimal"
)

var wayBetKinds = [...]string{"", "Position", "Double", "Dragon", "Draw", "Track"}
var wayBetNames = [...]string{"", "指定位置", "跟上期两面", "长龙投注", "开某投某", "追号"}
var wayBetFamilyMax = [...]int{0, 5, 4, 4, 3}

type wayInt int

func (v *wayInt) UnmarshalJSON(raw []byte) error {
	s := strings.Trim(string(raw), `"`)
	if s == "" || s == "null" {
		return nil
	}
	n, err := strconv.Atoi(s)
	*v = wayInt(n)
	return err
}

type wayBool bool

func (v *wayBool) UnmarshalJSON(raw []byte) error {
	b, err := strconv.ParseBool(strings.Trim(string(raw), `"`))
	*v = wayBool(b)
	return err
}

type wayBetDetail struct {
	Position  *wayInt
	BetOption []wayInt
	Positive  *wayBool `json:"IsPositiveBet,omitempty"`
}

type wayBetConfig struct {
	SettingID       wayInt `json:"SettingId,omitempty"`
	SettingName     string
	MoneyMode       wayInt
	MoneyReturnMode wayInt
	MoneyBetList    string
	MaxWinMoney     decimal.Decimal
	MaxLoseMoney    decimal.Decimal
	Details         []wayBetDetail `json:",omitempty"`
	DoubleType      []wayInt       `json:",omitempty"`
	LengthType      wayInt         `json:",omitempty"`
	MinLength       wayInt         `json:",omitempty"`
	MaxFollowCount  wayInt         `json:",omitempty"`
	Positive        *wayBool       `json:"IsPositiveBet,omitempty"`
	IsBetSame       *wayBool       `json:",omitempty"`
	Position        *wayInt        `json:",omitempty"`
	DrawResult      *wayInt        `json:",omitempty"`
	BetOption       []wayInt       `json:",omitempty"`
	CarNo           wayInt         `json:",omitempty"`
}

func (c wayBetConfig) ladder() ([]decimal.Decimal, error) {
	parts := strings.Split(c.MoneyBetList, ",")
	if len(parts) > 20 || c.MoneyMode < 0 || c.MoneyMode > 2 || (c.MoneyMode == 0 && len(parts) != 1) {
		return nil, fmt.Errorf("投注金额参数错误")
	}
	out := make([]decimal.Decimal, 0, len(parts))
	for _, part := range parts {
		part = strings.TrimSpace(part)
		if len(part) > 24 {
			return nil, fmt.Errorf("投注金额参数错误")
		}
		v, err := decimal.NewFromString(part)
		if err != nil || v.Exponent() < -6 || v.Exponent() > 12 || v.LessThan(decimal.RequireFromString(minBetMoney)) ||
			v.GreaterThan(decimal.NewFromInt(999999999999)) || !v.Equal(v.Round(2)) {
			return nil, fmt.Errorf("投注金额参数错误")
		}
		if len(out) > 0 && !v.GreaterThan(out[len(out)-1]) {
			return nil, fmt.Errorf("翻倍金额必须递增且金额不能重复")
		}
		out = append(out, v)
	}
	return out, nil
}

func decodeWayBet(raw []byte) (wayBetConfig, error) {
	var c wayBetConfig
	err := json.Unmarshal(raw, &c)
	return c, err
}

func (s *Service) validateWayBet(game, family, kind int, c *wayBetConfig) error {
	invalid := fmt.Errorf("方式投参数错误")
	c.SettingName = strings.TrimSpace(c.SettingName)
	if c.SettingName == "" {
		c.SettingName = wayBetNames[kind]
	}
	if len([]rune(c.SettingName)) > 100 {
		return invalid
	}
	if _, err := c.ladder(); err != nil {
		return err
	}
	if c.MoneyReturnMode == 0 {
		c.MoneyReturnMode = 1
	}
	if c.MoneyReturnMode != 1 && c.MoneyReturnMode != -1 {
		return invalid
	}
	for _, amount := range []decimal.Decimal{c.MaxWinMoney, c.MaxLoseMoney} {
		if amount.Exponent() < -6 || amount.Exponent() > 7 || amount.IsNegative() || amount.GreaterThan(decimal.NewFromInt(5000000)) {
			return invalid
		}
	}
	exists := func(bn int) bool {
		_, ok := s.odds.Lookup(game, bn)
		return ok && IsSupportedBet(game, bn) && !isCombinationMarket(bn/100)
	}
	check := func(options []wayInt, valid func(int) bool) bool {
		if len(options) == 0 || len(options) > 128 {
			return false
		}
		for _, v := range options {
			if !valid(int(v)) {
				return false
			}
		}
		return true
	}
	switch kind {
	case 1, 2:
		if len(c.Details) > 32 {
			return invalid
		}
		details := make([]wayBetDetail, 0, len(c.Details))
		byPosition := make(map[int]int)
		for _, d := range c.Details {
			// PC sends unchecked positions in Double forms.
			if kind == 2 && len(d.BetOption) == 0 {
				continue
			}
			if d.Position == nil {
				return invalid
			}
			p := int(*d.Position)
			if kind == 1 && !check(d.BetOption, func(o int) bool { return exists(wayPositionBetNo(family, p, o, false)) }) {
				return invalid
			}
			if kind == 2 && (d.Positive == nil || !check(d.BetOption, func(o int) bool {
				return exists(waySideBetNo(family, p, o, 1)) && exists(waySideBetNo(family, p, o, 2))
			})) {
				return invalid
			}
			// PC Keno can submit separate number and two-side rows for
			// one position; H5 edit readback expects one row per position.
			i, found := byPosition[p]
			if !found {
				i = len(details)
				byPosition[p] = i
				details = append(details, wayBetDetail{Position: d.Position, Positive: d.Positive})
			} else if kind == 2 && *details[i].Positive != *d.Positive {
				return invalid
			}
			seen := make(map[wayInt]bool)
			for _, o := range details[i].BetOption {
				seen[o] = true
			}
			for _, o := range d.BetOption {
				if !seen[o] {
					details[i].BetOption = append(details[i].BetOption, o)
					seen[o] = true
				}
			}
		}
		if len(details) == 0 {
			return invalid
		}
		c.Details = details
	case 3:
		if c.Positive == nil {
			c.Positive = c.IsBetSame
		}
		if c.Positive == nil || c.MinLength < 2 || c.MinLength > 30 ||
			(c.LengthType != 1 && c.LengthType != 2) || c.MaxFollowCount < 0 || c.MaxFollowCount > 1000 ||
			!check(c.DoubleType, func(o int) bool { return len(wayDragonPositions(family, o)) > 0 }) {
			return invalid
		}
		if c.MoneyMode != 0 && (c.LengthType != 2 || bool(*c.Positive) != (c.MoneyMode == 1)) {
			return invalid
		}
	case 4:
		if c.Position == nil || c.DrawResult == nil {
			return invalid
		}
		p := int(*c.Position)
		if p < 1 || p > [...]int{0, 10, 5, 8}[family] ||
			!exists(wayPositionBetNo(family, p, int(*c.DrawResult), true)) ||
			!check(c.BetOption, func(o int) bool { return exists(wayPositionBetNo(family, p, o, true)) }) {
			return invalid
		}
		if family == 3 {
			// H5's edit formatter decodes full BetNo strings even when
			// the PC write used a three-digit option suffix.
			*c.DrawResult = wayInt(wayPositionBetNo(family, p, int(*c.DrawResult), true))
			for i, o := range c.BetOption {
				c.BetOption[i] = wayInt(wayPositionBetNo(family, p, int(o), true))
			}
		}
	case 5:
		if c.CarNo < 1 || c.CarNo > 10 || !check(c.BetOption, func(o int) bool { return o >= 1 && o <= 10 }) {
			return invalid
		}
	}
	return nil
}

// Codes other than the captured racing example come from template and catalog
// inspection, not from real automatic orders. Keno Draw PC can send a suffix.
func wayPositionBetNo(f, p, o int, drawRule bool) int {
	switch f {
	case 1, 2:
		if o >= 11 && o <= 16 {
			return waySideBetNo(f, p, (o-11)/2+1, (o-11)%2+1)
		}
		if f == 1 && p >= 1 && p <= 10 && o >= 1 && o <= 10 {
			return (200+p)*1000 + 100 + o
		}
		if f == 2 && p >= 1 && p <= 5 && o >= 0 && o <= 9 {
			return (100+p)*1000 + 100 + o
		}
		if f == 2 && p == 1 && o == 17 && !drawRule {
			return 101403
		}
	case 3:
		if p < 0 || p > 8 {
			return 0
		}
		base := (400 + p) * 1000
		if drawRule && o >= 101 && o <= 702 {
			o += base
		}
		if o/1000 != 400+p {
			return 0
		}
		tail := o % 1000
		if p != 0 && tail >= 101 && tail <= 120 {
			return o
		}
		for cat := 1; cat <= 5; cat++ {
			if o == waySideBetNo(f, p, cat, 1) || o == waySideBetNo(f, p, cat, 2) {
				return o
			}
		}
	case 4:
		mt := k3MarketType(o)
		if (p == 1 && (mt == 13002 || mt == 13003)) || (p == 2 && mt == 13001) ||
			(p == 3 && (mt == 13010 || mt == 13011)) || (p == 4 && mt == 13021) ||
			(p == 5 && mt == 13030) || (p == 6 && mt == 13037) {
			return o
		}
	}
	return 0
}

func waySideBetNo(f, p, cat, side int) int {
	if cat < 1 || cat > 5 {
		return 0
	}
	switch f {
	case 1:
		if p == 11 && cat <= 2 {
			return 200100 + cat*100 + side
		}
		if p >= 1 && p <= 10 && (cat <= 2 || (cat == 3 && p <= 5)) {
			return (200+p)*1000 + (cat+1)*100 + side
		}
	case 2:
		if p == 6 && cat <= 2 {
			return 100100 + cat*100 + side
		}
		if p >= 1 && p <= 5 && (cat <= 2 || (cat == 3 && p == 1)) {
			return (100+p)*1000 + (cat+1)*100 + side
		}
	case 3:
		group := [...]int{0, 2, 3, 4, 6, 7}[cat]
		if p == 0 && (cat <= 2 || cat == 4) ||
			p >= 1 && p <= 8 && (cat != 3 || p <= 4) {
			return (400+p)*1000 + group*100 + side
		}
	case 4:
		if p == 1 && cat <= 2 {
			return 1300100 + cat*100 + side
		}
	}
	return 0
}

type wayMarket struct{ pos, cat int }

func wayDragonPositions(f, cat int) []wayMarket {
	var out []wayMarket
	switch {
	case f == 1 && cat >= 4 && cat <= 5:
		return []wayMarket{{11, cat - 3}}
	case f == 2 && cat >= 4 && cat <= 5:
		return []wayMarket{{6, cat - 3}}
	case f == 3 && cat >= 6 && cat <= 8:
		return []wayMarket{{0, [...]int{1, 2, 4}[cat-6]}}
	}
	maxPos := [...]int{0, 10, 5, 8, 1}[f]
	for p := 1; p <= maxPos; p++ {
		if waySideBetNo(f, p, cat, 1) != 0 {
			out = append(out, wayMarket{p, cat})
		}
	}
	return out
}

func waySide(game, family int, m wayMarket, nums []int) int {
	for side := 1; side <= 2; side++ {
		if bn := waySideBetNo(family, m.pos, m.cat, side); bn != 0 && ResultForBet(game, bn, nums) == ResultWin {
			return side
		}
	}
	// Inferred: a result with no winning side breaks the streak (including K3 triples).
	return 0
}

func wayStreaksEnded(game, family int, c wayBetConfig, history [][]int) bool {
	if len(history) == 0 {
		return false
	}
	for _, cat := range c.DoubleType {
		for _, m := range wayDragonPositions(family, int(cat)) {
			side := waySide(game, family, m, history[0])
			if side == 0 {
				continue
			}
			i := 1
			for i < len(history) && waySide(game, family, m, history[i]) == side {
				i++
			}
			if i == len(history) {
				return false
			}
		}
	}
	return true
}

func wayTargets(game, f, kind int, c wayBetConfig, history [][]int) []int {
	out := make([]int, 0)
	seen := make(map[int]bool)
	add := func(bn int) {
		if bn != 0 && !seen[bn] {
			seen[bn] = true
			out = append(out, bn)
		}
	}
	addOptions := func(p int, options []wayInt, drawRule bool) {
		for _, opt := range options {
			add(wayPositionBetNo(f, p, int(opt), drawRule))
		}
	}
	if kind != 1 && len(history) == 0 {
		return out
	}
	switch kind {
	case 1:
		for _, d := range c.Details {
			addOptions(int(*d.Position), d.BetOption, false)
		}
	case 2:
		for _, d := range c.Details {
			p := int(*d.Position)
			for _, cat := range d.BetOption {
				side := waySide(game, f, wayMarket{p, int(cat)}, history[0])
				if side != 0 {
					if !*d.Positive {
						side = 3 - side
					}
					add(waySideBetNo(f, p, int(cat), side))
				}
			}
		}
	case 3:
		for _, cat := range c.DoubleType {
			for _, m := range wayDragonPositions(f, int(cat)) {
				side := waySide(game, f, m, history[0])
				if side == 0 {
					continue
				}
				count := 1
				for count < len(history) && waySide(game, f, m, history[count]) == side {
					count++
				}
				if (c.LengthType == 1 && count != int(c.MinLength)) || count < int(c.MinLength) ||
					(c.LengthType == 2 && c.MaxFollowCount > 0 && count-int(c.MinLength) >= int(c.MaxFollowCount)) {
					continue
				}
				if !*c.Positive {
					side = 3 - side
				}
				add(waySideBetNo(f, m.pos, m.cat, side))
			}
		}
	case 4:
		p := int(*c.Position)
		if ResultForBet(game, wayPositionBetNo(f, p, int(*c.DrawResult), true), history[0]) == ResultWin {
			addOptions(p, c.BetOption, true)
		}
	case 5:
		for i, n := range history[0] {
			if n == int(c.CarNo) {
				addOptions(i+1, c.BetOption, false)
				break
			}
		}
	}
	return out
}

// Inferred beyond the template: a push leaves the step unchanged; the state
// belongs to a plan revision and concrete BetNo, not a target slot.
func wayNextStep(step, length int, mode, reset wayInt, result string) int {
	if mode == 0 || (result != ResultWin && result != ResultLose) {
		return step
	}
	if (mode == 1 && result == ResultWin) || (mode == 2 && result == ResultLose) {
		return min(step+1, length-1)
	}
	if reset == -1 {
		return max(0, step-1)
	}
	return 0
}
