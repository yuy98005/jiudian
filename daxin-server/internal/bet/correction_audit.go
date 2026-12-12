package bet

import (
	"fmt"
	"slices"
	"sort"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
)

// correctionAudit is an in-memory comparison, not a correction or posting request.
type correctionAudit struct {
	betID              uint64
	original, proposed correctionSnapshot
}

type correctionSnapshot struct {
	result draw.Result
	member settlementAmounts
	shares []BetShareResult
}

// correctionDelta is the deterministic before/after difference used for review.
// It only projects already calculated snapshots; it is not a posting instruction.
type correctionDelta struct {
	member correctionMemberDelta
	shares []correctionShareDelta
}

type correctionMemberDelta struct {
	statusFrom, statusTo       string
	payout, profit, water, net decimal.Decimal
}

type correctionShareDelta struct {
	level                                             int
	resultMoney, waterMoney, commissionDiff, oddsDiff decimal.Decimal
	profit, totalProfit, holdTurnover, profitTurnover decimal.Decimal
}

// newCorrectionAudit takes previously validated draw results and the original bet
// and share rows. Only the proposed side is calculated; the original is as booked.
func newCorrectionAudit(row Bet, original, proposed draw.Result, booked []BetShareResult, terms []BetShare) (*correctionAudit, error) {
	if row.ID == 0 || row.SettleStatus != 1 || row.PeriodNo == "" {
		return nil, fmt.Errorf("bet %d is not an identified settled bet", row.ID)
	}
	if original.GameID != row.GameID || original.PeriodNo != row.PeriodNo {
		return nil, fmt.Errorf("bet %d original draw mismatch", row.ID)
	}
	revised, err := calculateSettlement(row, &proposed)
	if err != nil {
		return nil, err
	}
	if err := validateCorrectionShares(row.ID, booked, terms); err != nil {
		return nil, err
	}

	before := correctionSnapshot{
		result: original,
		member: settlementAmounts{
			status: row.ResultStatus, payout: row.ResultMoney, profit: row.ProfitMoney,
			water: row.WaterMoney, netProfit: row.NetProfitMoney,
		},
		shares: booked,
	}.clone()
	sort.Slice(before.shares, func(i, j int) bool { return before.shares[i].Level < before.shares[j].Level })
	proposed.Numbers = slices.Clone(proposed.Numbers)
	after := correctionSnapshot{
		result: proposed,
		member: revised,
		shares: ComputeShareResults(row.ID, terms, row.TotalMoney, revised.profit, row.WaterRate, revised.status == "赢"),
	}
	return &correctionAudit{betID: row.ID, original: before, proposed: after}, nil
}

// delta returns member and per-level share differences as proposed minus booked.
// Levels are matched explicitly so callers do not depend on input ordering.
func (a *correctionAudit) delta() correctionDelta {
	before, after := a.originalSnapshot(), a.proposedSnapshot()
	booked := make(map[int]BetShareResult, len(before.shares))
	for _, share := range before.shares {
		booked[share.Level] = share
	}
	out := correctionDelta{
		member: correctionMemberDelta{
			statusFrom: before.member.status,
			statusTo:   after.member.status,
			payout:     after.member.payout.Sub(before.member.payout),
			profit:     after.member.profit.Sub(before.member.profit),
			water:      after.member.water.Sub(before.member.water),
			net:        after.member.netProfit.Sub(before.member.netProfit),
		},
		shares: make([]correctionShareDelta, 0, len(after.shares)),
	}
	for _, proposed := range after.shares {
		original := booked[proposed.Level]
		out.shares = append(out.shares, correctionShareDelta{
			level:          proposed.Level,
			resultMoney:    proposed.ResultMoney.Sub(original.ResultMoney),
			waterMoney:     proposed.WaterMoney.Sub(original.WaterMoney),
			commissionDiff: proposed.CommissionDiff.Sub(original.CommissionDiff),
			oddsDiff:       proposed.OddsDiff.Sub(original.OddsDiff),
			profit:         proposed.Profit.Sub(original.Profit),
			totalProfit:    proposed.TotalProfit.Sub(original.TotalProfit),
			holdTurnover:   proposed.HoldTurnover.Sub(original.HoldTurnover),
			profitTurnover: proposed.ProfitTurnover.Sub(original.ProfitTurnover),
		})
	}
	sort.Slice(out.shares, func(i, j int) bool { return out.shares[i].level < out.shares[j].level })
	return out
}

func validateCorrectionShares(betID uint64, booked []BetShareResult, terms []BetShare) error {
	levels := make(map[int]bool, len(terms))
	for _, term := range terms {
		if _, exists := levels[term.Level]; exists || term.BetID != betID {
			return fmt.Errorf("bet %d has invalid share terms at level %d", betID, term.Level)
		}
		levels[term.Level] = true
	}
	for _, share := range booked {
		if share.BetID != betID || !levels[share.Level] {
			return fmt.Errorf("bet %d has unmatched booked shares at level %d", betID, share.Level)
		}
		delete(levels, share.Level)
	}
	if len(levels) != 0 {
		return fmt.Errorf("bet %d has missing booked share levels", betID)
	}
	return nil
}

func (a *correctionAudit) originalSnapshot() correctionSnapshot { return a.original.clone() }
func (a *correctionAudit) proposedSnapshot() correctionSnapshot { return a.proposed.clone() }

func (s correctionSnapshot) clone() correctionSnapshot {
	s.result.Numbers = slices.Clone(s.result.Numbers)
	s.shares = slices.Clone(s.shares)
	return s
}
