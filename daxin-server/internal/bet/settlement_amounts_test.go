package bet

import (
	"encoding/json"
	"testing"

	"daxin-server/internal/draw"
	"github.com/shopspring/decimal"
)

func TestCalculateSettlementUsesBetSnapshot(t *testing.T) {
	const period = "20200101001"
	for _, tc := range []struct {
		name                       string
		game, betNo, marketID      int
		numbers                    []int
		children                   string
		stake, odds                string
		payout, profit, water, net string
	}{
		{"win", 2001, 201201, 2012, []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, "",
			"10", "1.9827", "19.827", "9.827", "0.0865", "9.9135"},
		{"loss", 2001, 201201, 2012, []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, "",
			"10", "1.9827", "0", "-10", "0.0865", "-9.9135"},
		{"tie", 2001, 200211, 0, []int{10, 1, 2, 3, 4, 5, 6, 7, 8, 9}, "",
			"10", "1.9827", "10", "0", "0.0865", "0.0865"},
		{"partial combination", 2202, 431000, 4310, []int{1, 2, 4, 5, 6, 7, 8, 9},
			`["01,02","01,03","02,03"]`, "6", "5.8", "11.6", "5.6", "0.0519", "5.6519"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			row := Bet{GameID: tc.game, BetNo: tc.betNo, MarketTypeID: tc.marketID, PeriodNo: period,
				SettleStatus: 1, CombinationItems: json.RawMessage(tc.children),
				TotalMoney: decimal.RequireFromString(tc.stake), Odds: decimal.RequireFromString(tc.odds),
				BetMoney: decimal.NewFromInt(2), WaterRate: decimal.RequireFromString("0.865")}
			result := &draw.Result{GameID: tc.game, PeriodNo: period, Numbers: tc.numbers}
			got, err := calculateSettlement(row, result)
			if err != nil {
				t.Fatal(err)
			}
			if got.payout.String() != tc.payout || got.profit.String() != tc.profit ||
				got.water.String() != tc.water || got.netProfit.String() != tc.net {
				t.Fatalf("payout=%s profit=%s water=%s net=%s", got.payout, got.profit, got.water, got.netProfit)
			}
			result.PeriodNo = "20200101002"
			if _, err := calculateSettlement(row, result); err == nil {
				t.Fatal("accepted a different period")
			}
		})
	}
}
