package bet

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"testing"
)

func TestArchiveCorrectionPreview(t *testing.T) {
	dir := t.TempDir()
	row, original, proposed, shares, terms := correctionAuditFixture()
	originalEvidence := fmt.Sprintf("%x", sha256.Sum256([]byte("original fixture")))
	proposedEvidence := fmt.Sprintf("%x", sha256.Sum256([]byte("proposed fixture")))
	var paths [8]string
	var wg sync.WaitGroup
	for i := range paths {
		wg.Add(1)
		go func() {
			defer wg.Done()
			var err error
			paths[i], err = ArchiveCorrectionPreview(dir, row, original, proposed, shares, terms, originalEvidence, proposedEvidence)
			if err != nil {
				t.Error(err)
			}
		}()
	}
	wg.Wait()
	for _, path := range paths {
		if path == "" || path != paths[0] {
			t.Fatalf("identical submissions did not converge: %v", paths)
		}
	}
	entries, err := os.ReadDir(dir)
	if err != nil || len(entries) != 1 {
		t.Fatalf("archive contains %d entries, err=%v", len(entries), err)
	}
	if info, err := entries[0].Info(); err != nil || info.Mode().Perm() != 0400 {
		t.Fatalf("archive entry must be read-only for its owner: %v, err=%v", info, err)
	}
	data, err := os.ReadFile(paths[0])
	if err != nil {
		t.Fatal(err)
	}
	if filepath.Base(paths[0]) != fmt.Sprintf("%x.json", sha256.Sum256(data)) {
		t.Fatal("archive name does not bind the recorded bytes")
	}
	var record struct {
		Approval string
		BetID    uint64
		Original struct {
			EvidenceSHA256 string
			Draw           struct{ Codes string }
			Member         struct{ Payout string }
		}
		Proposed struct {
			EvidenceSHA256 string
			Draw           struct{ Codes string }
			Member         struct{ Payout string }
		}
		Delta struct {
			Member struct{ Payout, Water string }
			Shares []struct {
				Level       int
				TotalProfit string
			}
		}
	}
	if err := json.Unmarshal(data, &record); err != nil {
		t.Fatal(err)
	}
	if record.Approval != "manual_approval_required" || record.BetID != row.ID ||
		record.Original.EvidenceSHA256 != originalEvidence || record.Proposed.EvidenceSHA256 != proposedEvidence ||
		record.Original.Draw.Codes != original.Codes || record.Proposed.Draw.Codes != proposed.Codes ||
		record.Original.Member.Payout != "19.827" || record.Proposed.Member.Payout != "0" ||
		record.Delta.Member.Payout != "-19.827" || record.Delta.Member.Water != "0" ||
		len(record.Delta.Shares) != 2 || record.Delta.Shares[0].Level != 0 || record.Delta.Shares[0].TotalProfit != "9.827" ||
		record.Delta.Shares[1].Level != 2 || record.Delta.Shares[1].TotalProfit != "9.9135" {
		t.Fatalf("unusable audit record: %s", data)
	}
	otherEvidence := fmt.Sprintf("%x", sha256.Sum256([]byte("another evidence fixture")))
	next, err := ArchiveCorrectionPreview(dir, row, original, proposed, shares, terms, originalEvidence, otherEvidence)
	if err != nil || next == paths[0] {
		t.Fatalf("changed evidence did not produce a separate record: %q, %v", next, err)
	}
	if err := os.Chmod(paths[0], 0600); err != nil {
		t.Fatal(err)
	}
	tampered := bytes.Clone(data)
	tampered[0] = '['
	if err := os.WriteFile(paths[0], tampered, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := ArchiveCorrectionPreview(dir, row, original, proposed, shares, terms, originalEvidence, proposedEvidence); err == nil {
		t.Fatal("archive accepted a conflicting existing file")
	}
	if got, err := os.ReadFile(paths[0]); err != nil || !bytes.Equal(got, tampered) {
		t.Fatalf("archive replaced an existing file: %q, %v", got, err)
	}
}

func TestArchiveCorrectionPreviewRejectsIncompleteEvidence(t *testing.T) {
	dir := t.TempDir()
	row, original, proposed, shares, terms := correctionAuditFixture()
	digest := fmt.Sprintf("%x", sha256.Sum256([]byte("fixture")))
	if _, err := ArchiveCorrectionPreview(dir, row, original, proposed, shares, terms, digest, ""); err == nil {
		t.Error("missing proposed evidence accepted")
	}
	if _, err := ArchiveCorrectionPreview(dir, row, original, proposed, shares[:1], terms, digest, digest); err == nil {
		t.Error("missing booked level accepted")
	}
	if _, err := ArchiveCorrectionPreview(dir, row, original, proposed, nil, nil, digest, digest); err == nil {
		t.Error("missing all share evidence accepted")
	}
	proposed.Numbers[0], proposed.Numbers[9] = proposed.Numbers[9], proposed.Numbers[0]
	if _, err := ArchiveCorrectionPreview(dir, row, original, proposed, shares, terms, digest, digest); err == nil {
		t.Error("inconsistent proposed codes and numbers accepted")
	}
	if entries, err := os.ReadDir(dir); err != nil || len(entries) != 0 {
		t.Fatalf("invalid input left %d archive entries, err=%v", len(entries), err)
	}
}
