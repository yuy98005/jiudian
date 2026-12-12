package bet

import (
	"testing"

	"daxin-server/internal/draw"
	"github.com/shopspring/decimal"
)

func correctionAuditFixture() (Bet, draw.Result, draw.Result, []BetShareResult, []BetShare) {
	d := decimal.RequireFromString
	row := Bet{
		ID: 1, GameID: 2001, PeriodNo: "20200101001", BetNo: 201201, MarketTypeID: 2012,
		BetMoney: d("10"), TotalMoney: d("10"), Odds: d("1.9827"), WaterRate: d("0.865"),
		SettleStatus: 1, ResultStatus: "赢", ResultMoney: d("19.827"), ProfitMoney: d("9.827"),
		WaterMoney: d("0.0865"), NetProfitMoney: d("9.9135"),
	}
	original := draw.Result{GameID: row.GameID, PeriodNo: row.PeriodNo, Source: "fixture_original",
		Codes: "06,01,02,03,04,05,07,08,09,10", Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}}
	proposed := draw.Result{GameID: row.GameID, PeriodNo: row.PeriodNo, Source: "fixture_proposed",
		Codes: "01,02,03,04,05,06,07,08,09,10", Numbers: []int{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}}
	terms := []BetShare{
		{BetID: row.ID, Level: 2, HoldRate: d("50"), UpperHoldSum: d("100"), WaterRate: row.WaterRate, Odds: row.Odds},
		{BetID: row.ID, Level: 0, HoldRate: d("50"), UpperHoldSum: d("50"), WaterRate: d("1"), Odds: d("2")},
	}
	computedShares := ComputeShareResults(row.ID, terms, row.TotalMoney, row.ProfitMoney, row.WaterRate, true)
	originalShares := []BetShareResult{computedShares[1], computedShares[0]}
	return row, original, proposed, originalShares, terms
}

func TestCorrectionAuditPreservesOriginalAndPreviewsProposed(t *testing.T) {
	row, original, proposed, originalShares, terms := correctionAuditFixture()
	audit, err := newCorrectionAudit(row, original, proposed, originalShares, terms)
	if err != nil {
		t.Fatal(err)
	}
	before, after := audit.originalSnapshot(), audit.proposedSnapshot()
	if audit.betID != row.ID || before.result.Codes != original.Codes || after.result.Codes != proposed.Codes ||
		before.result.Source != original.Source || after.result.Source != proposed.Source {
		t.Fatal("audit lost the original or proposed draw identity")
	}
	if before.member.status != "赢" || after.member.status != "输" {
		t.Fatalf("statuses: %q -> %q", before.member.status, after.member.status)
	}
	for _, tc := range []struct {
		field, want   string
		before, after decimal.Decimal
	}{
		{"payout", "-19.827", before.member.payout, after.member.payout},
		{"profit", "-19.827", before.member.profit, after.member.profit},
		{"water", "0", before.member.water, after.member.water},
		{"net", "-19.827", before.member.netProfit, after.member.netProfit},
	} {
		if got := tc.after.Sub(tc.before).String(); got != tc.want {
			t.Errorf("%s delta = %s, want %s", tc.field, got, tc.want)
		}
	}
	if len(before.shares) != 2 || len(after.shares) != 2 {
		t.Fatalf("share counts: %d -> %d", len(before.shares), len(after.shares))
	}
	for i, want := range []struct {
		level int
		delta string
	}{{0, "9.827"}, {2, "9.9135"}} {
		if before.shares[i].Level != want.level || after.shares[i].Level != want.level ||
			after.shares[i].TotalProfit.Sub(before.shares[i].TotalProfit).String() != want.delta {
			t.Errorf("unexpected share comparison for level %d", want.level)
		}
	}
	if originalShares[0].Level != 2 || terms[0].Level != 2 {
		t.Fatal("audit reordered caller input")
	}
}

func TestCorrectionAuditDeltaMatchesMemberAndReportFields(t *testing.T) {
	row, original, proposed, originalShares, terms := correctionAuditFixture()
	audit, err := newCorrectionAudit(row, original, proposed, originalShares, terms)
	if err != nil {
		t.Fatal(err)
	}
	delta := audit.delta()
	if delta.member.statusFrom != "赢" || delta.member.statusTo != "输" {
		t.Fatalf("member status delta %q -> %q", delta.member.statusFrom, delta.member.statusTo)
	}
	for _, tc := range []struct {
		field, want string
		got         decimal.Decimal
	}{
		{"payout", "-19.827", delta.member.payout},
		{"profit", "-19.827", delta.member.profit},
		{"water", "0", delta.member.water},
		{"net", "-19.827", delta.member.net},
	} {
		if got := tc.got.String(); got != tc.want {
			t.Errorf("member %s delta = %s, want %s", tc.field, got, tc.want)
		}
	}
	if len(delta.shares) != 2 || delta.shares[0].level != 0 || delta.shares[1].level != 2 {
		t.Fatalf("unexpected share delta ordering: %+v", delta.shares)
	}
	shares := map[int]correctionShareDelta{}
	for _, share := range delta.shares {
		shares[share.level] = share
	}
	for _, tc := range []struct {
		level                                             int
		resultMoney, waterMoney, commissionDiff, oddsDiff string
		profit, totalProfit, holdTurnover, profitTurnover string
	}{
		{0, "9.9135", "0", "0", "-0.0865", "9.9135", "9.827", "0", "-9.9135"},
		{2, "9.9135", "0", "0", "0", "9.9135", "9.9135", "0", "-19.827"},
	} {
		share := shares[tc.level]
		for _, check := range []struct {
			field, want, got string
		}{
			{"result money", tc.resultMoney, share.resultMoney.String()},
			{"water money", tc.waterMoney, share.waterMoney.String()},
			{"commission diff", tc.commissionDiff, share.commissionDiff.String()},
			{"odds diff", tc.oddsDiff, share.oddsDiff.String()},
			{"profit", tc.profit, share.profit.String()},
			{"total profit", tc.totalProfit, share.totalProfit.String()},
			{"hold turnover", tc.holdTurnover, share.holdTurnover.String()},
			{"profit turnover", tc.profitTurnover, share.profitTurnover.String()},
		} {
			if check.got != check.want {
				t.Errorf("level %d %s delta = %s, want %s", tc.level, check.field, check.got, check.want)
			}
		}
	}
}

func TestCorrectionAuditSnapshotsDoNotAliasInputsOrReturnedCopies(t *testing.T) {
	row, original, proposed, shares, terms := correctionAuditFixture()
	row.ResultMoney = decimal.NewFromInt(17)
	shares[1].TotalProfit = decimal.NewFromInt(-3)
	audit, err := newCorrectionAudit(row, original, proposed, shares, terms)
	if err != nil {
		t.Fatal(err)
	}
	original.Numbers[0], proposed.Numbers[0], shares[1].Level = 99, 98, 9
	before, after := audit.originalSnapshot(), audit.proposedSnapshot()
	before.result.Numbers[0], after.result.Numbers[0] = 97, 96
	before.shares[0].Level, after.shares[0].Level = 8, 7
	before, after = audit.originalSnapshot(), audit.proposedSnapshot()
	if before.result.Numbers[0] != 6 || after.result.Numbers[0] != 1 ||
		before.shares[0].Level != 0 || after.shares[0].Level != 0 {
		t.Fatal("audit snapshots changed through a caller-owned slice")
	}
	if before.member.payout.String() != "17" || before.shares[0].TotalProfit.String() != "-3" {
		t.Fatal("audit recomputed original booked values instead of preserving them")
	}
}

func TestCorrectionAuditRejectsUnrelatedOrIncompleteInputs(t *testing.T) {
	for _, name := range []string{"unsettled", "original period", "proposed game", "share bet", "share level", "missing share", "duplicate share"} {
		t.Run(name, func(t *testing.T) {
			row, original, proposed, shares, terms := correctionAuditFixture()
			switch name {
			case "unsettled":
				row.SettleStatus = 0
			case "original period":
				original.PeriodNo = "20200101002"
			case "proposed game":
				proposed.GameID = 2002
			case "share bet":
				terms[0].BetID++
			case "share level":
				shares[0].Level++
			case "missing share":
				shares = shares[:1]
			case "duplicate share":
				shares[0] = shares[1]
			}
			if audit, err := newCorrectionAudit(row, original, proposed, shares, terms); audit != nil || err == nil {
				t.Fatal("expected rejection without an audit")
			}
		})
	}
}
