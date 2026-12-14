package bet

import (
	"context"
	"encoding/json"
	"net/http/httptest"
	"net/url"
	"os"
	"strings"
	"testing"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
)

type receiptMember int64

func (m receiptMember) ParseToken(string) (int64, bool) { return int64(m), true }

func TestReceiptWriteFailureRollsBackDebit(t *testing.T) {
	tx := betIntegrationDB(t).Begin()
	defer tx.Rollback()
	member := createBetTestAccount(t, tx, "1000")
	// Shadow only this transaction's receipt table. Allow the claim but reject the final write.
	if err := tx.Exec(`CREATE TEMP TABLE bet_receipts
		(LIKE public.bet_receipts INCLUDING ALL, CHECK (outcome IS NULL)) ON COMMIT DROP`).Error; err != nil {
		t.Fatal(err)
	}
	svc := newTestBetService(t, tx, &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: "20200101001"}})
	var req PlaceRequest
	if err := json.Unmarshal([]byte(`{"GameId":2001,"PeriodNo":"20200101001","BetItems":[{"BetNo":201101,"Odds":"9.9135","BetMoney":"10"}]}`), &req); err != nil {
		t.Fatal(err)
	}
	_, err := svc.placeOnce(context.Background(), member, req, "receipt-rollback")
	if err == nil || !strings.Contains(err.Error(), "23514") {
		t.Fatalf("expected receipt constraint failure, got %v", err)
	}
	var intact bool
	if err := tx.Raw(`SELECT balance = 1000
		AND NOT EXISTS (SELECT 1 FROM bets WHERE member_id = accounts.member_id)
		AND NOT EXISTS (SELECT 1 FROM balance_logs WHERE member_id = accounts.member_id)
		AND NOT EXISTS (SELECT 1 FROM bet_receipts WHERE member_id = accounts.member_id)
		FROM accounts WHERE member_id = ?`, member).Row().Scan(&intact); err != nil || !intact {
		t.Fatalf("partial debit or receipt: intact=%t err=%v", intact, err)
	}
}

func TestConcurrentConfirmationReceipt(t *testing.T) {
	// Concurrent connections need a committed fixture. Only use the disposable cluster.
	if !strings.HasPrefix(os.Getenv("DAXIN_DATABASE_URL"), "host=/tmp/daxin-riz1312-") {
		t.Skip("requires isolated-go-tests")
	}
	db := betIntegrationDB(t)
	member := createCommittedBetAccount(t, db, "1000")
	other := createCommittedBetAccount(t, db, "1000")
	t.Cleanup(func() {
		if err := db.Exec("DELETE FROM bet_receipts WHERE member_id IN (?, ?)", member, other).Error; err != nil {
			t.Error(err)
		}
	})
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: "20200101001"}}
	svc := newTestBetService(t, db, provider)
	router := gin.New()
	router.POST("/Bet/DoBet", NewHandler(svc, receiptMember(member)).DoBet)
	const body = `{"GameId":2001,"PeriodNo":"20200101001","BetItems":[{"BetNo":201101,"Odds":"9.9135","BetMoney":"10"}]}`
	const key = "first-confirmation"
	send := func(id, data string) string {
		form := url.Values{"betParams": {data}}
		req := httptest.NewRequest("POST", "/Bet/DoBet", strings.NewReader(form.Encode()))
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		req.Header.Set("Authorization", "Bearer fixture")
		req.Header.Set("Idempotency-Key", id)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		return rec.Body.String()
	}
	start := make(chan struct{})
	responses := make(chan string, 4)
	for i := 0; i < cap(responses); i++ {
		go func() {
			<-start
			responses <- send(key, body)
		}()
	}
	close(start)
	first := <-responses
	var outcome PlaceOutcome
	if err := json.Unmarshal([]byte(first), &outcome); err != nil || outcome.Status != 1 ||
		outcome.Data == nil || len(outcome.Data.BetItems) != 1 || outcome.Data.BetItems[0].BetID == 0 {
		t.Fatalf("first response: %s", first)
	}
	for i := 1; i < cap(responses); i++ {
		if next := <-responses; next != first {
			t.Fatalf("concurrent receipt differs: %s vs %s", next, first)
		}
	}
	provider.period.IsClosed = true
	if send(key, body) != first {
		t.Fatal("lost receipt after close")
	}
	provider.period.IsClosed = false
	if !strings.Contains(send(key, strings.Replace(body, `"10"`, `"20"`, 1)), `"Status":2`) {
		t.Fatal("same key accepted a different amount")
	}
	if next := send("second-confirmation", body); next == first || !strings.Contains(next, `"Status":1`) {
		t.Fatalf("new confirmation not distinct: %s", next)
	}
	var req PlaceRequest
	if err := json.Unmarshal([]byte(body), &req); err != nil {
		t.Fatal(err)
	}
	if out, err := svc.placeOnce(context.Background(), other, req, key); err != nil || out.Status != 1 ||
		out.Data.BetItems[0].BetID == outcome.Data.BetItems[0].BetID {
		t.Fatal("receipt crossed members")
	}
	var balance, orders, debits int
	if err := db.Raw(`SELECT balance::int,
		(SELECT count(*) FROM bets WHERE member_id = accounts.member_id),
		(SELECT count(*) FROM balance_logs WHERE member_id = accounts.member_id AND change_type='bet')
		FROM accounts WHERE member_id=?`, member).Row().Scan(&balance, &orders, &debits); err != nil {
		t.Fatal(err)
	}
	if balance != 980 || orders != 2 || debits != 2 {
		t.Fatalf("balance=%d orders=%d debits=%d", balance, orders, debits)
	}
}
