package bet

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"daxin-server/internal/draw"
)

type correctionRecord struct {
	Version            int
	Approval           string
	BetID              uint64
	Original, Proposed correctionRecordSnapshot
	Delta              correctionRecordDelta
}

type correctionRecordSnapshot struct {
	EvidenceSHA256 string
	Draw           draw.Result
	Status         string
	Member         correctionRecordAmounts
	Shares         []correctionRecordShare
}

type correctionRecordAmounts struct {
	Payout, Profit, Water, Net string
}

type correctionRecordShare struct {
	Level                                             int
	ResultMoney, WaterMoney, CommissionDiff, OddsDiff string
	Profit, TotalProfit, HoldTurnover, ProfitTurnover string
}

func recordShare(s BetShareResult) correctionRecordShare {
	return correctionRecordShare{
		Level: s.Level, ResultMoney: s.ResultMoney.String(), WaterMoney: s.WaterMoney.String(),
		CommissionDiff: s.CommissionDiff.String(), OddsDiff: s.OddsDiff.String(), Profit: s.Profit.String(),
		TotalProfit: s.TotalProfit.String(), HoldTurnover: s.HoldTurnover.String(), ProfitTurnover: s.ProfitTurnover.String(),
	}
}

type correctionRecordDelta struct {
	StatusFrom, StatusTo string
	Member               correctionRecordAmounts
	Shares               []correctionRecordShare
}

// ArchiveCorrectionPreview records a comparison in an offline, caller-owned
// archive. The caller must independently verify the provenance, completeness,
// and digests of the captured evidence. The function cannot approve or post it.
func ArchiveCorrectionPreview(dir string, row Bet, original, proposed draw.Result, booked []BetShareResult, terms []BetShare, originalSHA256, proposedSHA256 string) (string, error) {
	for _, digest := range []string{originalSHA256, proposedSHA256} {
		if decoded, err := hex.DecodeString(digest); err != nil || len(decoded) != sha256.Size {
			return "", errors.New("original and proposed evidence SHA-256 digests are required")
		}
	}
	if len(booked) == 0 || len(terms) == 0 {
		return "", errors.New("booked share results and their captured terms are required")
	}
	for _, result := range []draw.Result{original, proposed} {
		if err := draw.ValidateResultNumbers(result); err != nil {
			return "", err
		}
	}
	audit, err := newCorrectionAudit(row, original, proposed, booked, terms)
	if err != nil {
		return "", err
	}
	snapshot := func(s correctionSnapshot, digest string) correctionRecordSnapshot {
		shares := make([]correctionRecordShare, 0, len(s.shares))
		for _, share := range s.shares {
			shares = append(shares, recordShare(share))
		}
		return correctionRecordSnapshot{
			EvidenceSHA256: strings.ToLower(digest), Draw: s.result, Status: s.member.status,
			Member: correctionRecordAmounts{s.member.payout.String(), s.member.profit.String(), s.member.water.String(), s.member.netProfit.String()},
			Shares: shares,
		}
	}
	delta := audit.delta()
	shares := make([]correctionRecordShare, 0, len(delta.shares))
	for _, d := range delta.shares {
		shares = append(shares, correctionRecordShare{
			Level: d.level, ResultMoney: d.resultMoney.String(), WaterMoney: d.waterMoney.String(),
			CommissionDiff: d.commissionDiff.String(), OddsDiff: d.oddsDiff.String(), Profit: d.profit.String(),
			TotalProfit: d.totalProfit.String(), HoldTurnover: d.holdTurnover.String(), ProfitTurnover: d.profitTurnover.String(),
		})
	}
	record := correctionRecord{
		Version: 1, Approval: "manual_approval_required", BetID: row.ID,
		Original: snapshot(audit.original, originalSHA256),
		Proposed: snapshot(audit.proposed, proposedSHA256),
		Delta: correctionRecordDelta{
			StatusFrom: delta.member.statusFrom, StatusTo: delta.member.statusTo,
			Member: correctionRecordAmounts{delta.member.payout.String(), delta.member.profit.String(), delta.member.water.String(), delta.member.net.String()},
			Shares: shares,
		},
	}
	data, err := json.MarshalIndent(record, "", "  ")
	if err != nil {
		return "", err
	}
	return publishCorrectionRecord(dir, append(data, '\n'))
}

func publishCorrectionRecord(dir string, data []byte) (string, error) {
	parent, err := os.Open(dir)
	if err != nil {
		return "", err
	}
	defer parent.Close()
	temp, err := os.CreateTemp(dir, ".correction-preview-*")
	if err != nil {
		return "", err
	}
	defer os.Remove(temp.Name())
	defer temp.Close()
	if _, err := temp.Write(data); err != nil {
		return "", err
	}
	if err := temp.Chmod(0400); err != nil {
		return "", err
	}
	if err := temp.Sync(); err != nil {
		return "", err
	}
	if err := temp.Close(); err != nil {
		return "", err
	}
	path := filepath.Join(dir, fmt.Sprintf("%x.json", sha256.Sum256(data)))
	// Link publishes complete bytes atomically without replacing any existing name.
	if err := os.Link(temp.Name(), path); err != nil {
		if !errors.Is(err, os.ErrExist) {
			return "", err
		}
		info, err := os.Lstat(path)
		if err != nil {
			return "", err
		}
		if !info.Mode().IsRegular() || info.Size() != int64(len(data)) {
			return "", errors.New("existing correction archive entry conflicts with preview")
		}
		existing, err := os.ReadFile(path)
		if err != nil {
			return "", err
		}
		if !bytes.Equal(existing, data) {
			return "", errors.New("existing correction archive entry conflicts with preview")
		}
	}
	if err := os.Remove(temp.Name()); err != nil {
		return "", err
	}
	if err := parent.Sync(); err != nil {
		return "", err
	}
	return path, nil
}
