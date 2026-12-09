package draw

import (
	"context"
	"errors"
	"fmt"
	"sync"
	"testing"
	"time"
)

type memoryResultStore struct {
	mu    sync.Mutex
	rows  map[string]*Result
	saves int
}

func newMemoryResultStore() *memoryResultStore {
	return &memoryResultStore{rows: make(map[string]*Result)}
}

func memoryKey(gameID int, periodNo string) string {
	return fmt.Sprintf("%d:%s", gameID, periodNo)
}

func cloneResult(result *Result) *Result {
	if result == nil {
		return nil
	}
	out := *result
	out.Numbers = append([]int(nil), result.Numbers...)
	return &out
}

func (s *memoryResultStore) FindResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return cloneResult(s.rows[memoryKey(gameID, periodNo)]), nil
}

func (s *memoryResultStore) SaveResult(ctx context.Context, result *Result) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	key := memoryKey(result.GameID, result.PeriodNo)
	if _, exists := s.rows[key]; !exists {
		s.rows[key] = cloneResult(result)
		s.saves++
	}
	return nil
}

func serviceAt(store *memoryResultStore, now time.Time) *Service {
	src := NewLocal()
	src.now = func() time.Time { return now }
	svc := NewService(src, store)
	svc.now = func() time.Time { return now }
	return svc
}

func TestServiceResultPersistsDeterministically(t *testing.T) {
	store := newMemoryResultStore()
	svc := serviceAt(store, time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local))

	first, err := svc.Result(context.Background(), 2001, "20261209001")
	if err != nil {
		t.Fatalf("Result: %v", err)
	}
	if first.Codes != "09,01,07,05,08,10,03,02,06,04" {
		t.Fatalf("Codes=%q", first.Codes)
	}
	if first.Source != "local" || len(first.Numbers) != 10 {
		t.Fatalf("unexpected result metadata: %+v", first)
	}

	second, err := svc.Result(context.Background(), 2001, "20261209001")
	if err != nil {
		t.Fatalf("Result second: %v", err)
	}
	if second.Codes != first.Codes {
		t.Fatalf("second codes=%q, want %q", second.Codes, first.Codes)
	}
	if store.saves != 1 {
		t.Fatalf("store saves=%d, want 1 (result must be idempotent)", store.saves)
	}
}

func TestServiceRejectsUndrawnPeriod(t *testing.T) {
	drawTS, err := PeriodDrawUnix(2001, "20261209001")
	if err != nil {
		t.Fatal(err)
	}
	svc := serviceAt(newMemoryResultStore(), time.Unix(drawTS-1, 0))
	_, err = svc.Result(context.Background(), 2001, "20261209001")
	if !errors.Is(err, ErrPeriodNotDrawn) {
		t.Fatalf("err=%v, want ErrPeriodNotDrawn", err)
	}
}

func TestServiceDefaultResultIsPreviousPeriod(t *testing.T) {
	now := time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local)
	svc := serviceAt(newMemoryResultStore(), now)
	current, err := svc.CurrentPeriod(context.Background(), 2001)
	if err != nil {
		t.Fatal(err)
	}
	result, err := svc.Result(context.Background(), 2001, "")
	if err != nil {
		t.Fatal(err)
	}
	if result.PeriodNo != current.PrevNo {
		t.Fatalf("default result period=%s, want current previous %s", result.PeriodNo, current.PrevNo)
	}
}

func TestServiceRejectsInvalidInput(t *testing.T) {
	svc := serviceAt(newMemoryResultStore(), time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local))
	if _, err := svc.Result(context.Background(), 2999, "20261209001"); !errors.Is(err, ErrUnknownGame) {
		t.Fatalf("unknown game err=%v", err)
	}
	if _, err := svc.Result(context.Background(), 2001, "20261209481"); !errors.Is(err, ErrInvalidPeriod) {
		t.Fatalf("invalid period err=%v", err)
	}
}
