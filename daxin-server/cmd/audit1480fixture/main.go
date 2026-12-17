// RIZ-1480 audit fixture generator: emits SQL for a synthetic report scenario.
// One member has a normal bet, a real-zero bet and a missing-share-snapshot
// bet on the same report day; a second unrelated line has one normal bet; a
// third line has only a missing-share-snapshot bet. Shares and share results
// are produced by the product's own functions.
package main

import (
	"flag"
	"fmt"
	"os"
	"strings"

	"daxin-server/internal/bet"

	"github.com/shopspring/decimal"
)

type fixtureBet struct {
	id        int64
	memberID  int64
	periodNo  string
	stake     string
	result    string // member net result (negative = lose)
	waterRate string
	win       bool
	missing   bool
	chain     []bet.ShareNode
}

func main() {
	day := flag.String("day", "", "report day YYYY-MM-DD")
	flag.Parse()
	if *day == "" {
		fmt.Fprintln(os.Stderr, "usage: audit1480fixture -day YYYY-MM-DD")
		os.Exit(2)
	}
	compact := strings.ReplaceAll(*day, "-", "")

	const (
		rootID       = 4327465 // zzk688, level 2
		agentID      = 4330041 // dxqa02, level 3
		memberID     = 4330043 // hyqa02, level 11
		agent2ID     = 4329962 // dx78132730, level 3 (unrelated line)
		member2ID    = 9500001 // synthetic member under the unrelated line
		agentPureID  = 9500010 // line whose only bet has no share snapshot
		memberPureID = 9500011
	)

	chain := func(member, agent int64) []bet.ShareNode {
		return []bet.ShareNode{
			{MemberID: member, Level: bet.LevelMember, WaterRate: decimal.RequireFromString("0.865"), Odds: decimal.RequireFromString("1.9")},
			{MemberID: agent, Level: 3, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50), WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
			{MemberID: rootID, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20), WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		}
	}

	bets := []fixtureBet{
		{id: 920001, memberID: memberID, periodNo: compact + "001", stake: "100", result: "-100", waterRate: "0.865", win: false, chain: chain(memberID, agentID)},
		{id: 920002, memberID: memberID, periodNo: compact + "001", stake: "0", result: "0", waterRate: "0.865", win: false, chain: chain(memberID, agentID)},
		{id: 920003, memberID: memberID, periodNo: compact + "002", stake: "24", result: "-24", waterRate: "0.865", win: false, missing: true, chain: chain(memberID, agentID)},
		{id: 920004, memberID: member2ID, periodNo: compact + "001", stake: "50", result: "45", waterRate: "0.865", win: true, chain: chain(member2ID, agent2ID)},
		{id: 920005, memberID: memberPureID, periodNo: compact + "003", stake: "8", result: "-8", waterRate: "0.865", win: false, missing: true, chain: chain(memberPureID, agentPureID)},
	}

	var b strings.Builder
	fmt.Fprintf(&b, `INSERT INTO accounts (member_id, account, nickname, member_level, parent_id) VALUES
(%d, 'zzk688', 'zzk688', 2, 0), (%d, 'dxqa02', 'dxqa02', 3, %d),
(%d, 'hyqa02', 'hyqa02', 11, %d), (%d, 'dx78132730', 'dx78132730', 3, %d),
(%d, 'm-unrel', 'm-unrel', 11, %d),
(%d, 'dxpure1480', 'dxpure1480', 3, %d), (%d, 'mpure1480', 'mpure1480', 11, %d);
`, rootID, agentID, rootID, memberID, agentID, agent2ID, rootID, member2ID, agent2ID,
		agentPureID, rootID, memberPureID, agentPureID)

	for _, fb := range bets {
		stake := decimal.RequireFromString(fb.stake)
		result := decimal.RequireFromString(fb.result)
		water := decimal.RequireFromString(fb.waterRate)
		shares, err := bet.ComputeShares(fb.chain, true, decimal.NewFromInt(95))
		if err != nil {
			fmt.Fprintf(os.Stderr, "bet %d ComputeShares: %v\n", fb.id, err)
			os.Exit(1)
		}
		status := "输"
		if fb.win {
			status = "赢"
		}
		payout := stake.Add(result)
		waterMoney := stake.Mul(water).Div(decimal.NewFromInt(100))
		fmt.Fprintf(&b, `INSERT INTO bets (id, member_id, game_id, period_no, bet_no, market_type_id,
    odds, bet_money, total_money, water_rate, settle_status, result_status,
    result_money, water_money, profit_money, net_profit_money, bet_no_name, serial_no, created_at)
VALUES (%d, %d, 2001, '%s', 201302, 21002, 1.9, %s, %s, %s, 1, '%s', %s, %s, %s, %s, '第一名', %d, '%s 10:00:00+08');
`, fb.id, fb.memberID, fb.periodNo, fb.stake, fb.stake, fb.waterRate, status,
			payout.String(), waterMoney.String(), result.String(), result.Add(waterMoney).String(),
			fb.id, *day)
		if fb.missing {
			continue
		}
		for _, s := range shares {
			fmt.Fprintf(&b, `INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
VALUES (%d, %d, %d, %s, %s, %s, %s);
`, fb.id, s.Level, s.MemberID, s.HoldRate.String(), s.UpperHoldSum.String(), s.WaterRate.String(), s.Odds.String())
		}
		for _, r := range bet.ComputeShareResults(uint64(fb.id), shares, stake, result, water, fb.win) {
			fmt.Fprintf(&b, `INSERT INTO bet_share_results (bet_id, level, result_money, water_money, commission_diff,
    odds_diff, profit, total_profit, hold_turnover, profit_turnover)
VALUES (%d, %d, %s, %s, %s, %s, %s, %s, %s, %s);
`, fb.id, r.Level, r.ResultMoney.String(), r.WaterMoney.String(), r.CommissionDiff.String(),
				r.OddsDiff.String(), r.Profit.String(), r.TotalProfit.String(), r.HoldTurnover.String(), r.ProfitTurnover.String())
		}
	}
	fmt.Print(b.String())
}
