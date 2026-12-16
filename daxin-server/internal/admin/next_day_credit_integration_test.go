package admin

import (
	"context"
	"fmt"
	"strings"
	"testing"
	"time"

	"daxin-server/internal/store"
)

func TestNextDayCreditApplication(t *testing.T) {
	for _, scenario := range []string{"boundary", "first-scan-after-boundary", "missed-day", "audit-failure"} {
		t.Run(scenario, func(t *testing.T) {
			tx := accountWriteIntegrationDB(t).Begin()
			defer tx.Rollback()
			router := newAccountWriteTestRouter(t, tx)
			parent := awInsertAccount(t, tx, "next-day-parent", 2, 0, 0, 1, "880", "1000", "0")
			child := awInsertAccount(t, tx, "next-day-credit", 11, parent, 2, 1, "80", "100", "0")
			cash := awInsertAccount(t, tx, "next-day-cash", 11, parent, 2, 2, "37", "0", "0")
			headers := map[string]string{"Authorization": "Bearer " + awMintToken(t, parent)}
			code, res := awPost(t, router, "/api/manage/account/update", map[string]any{
				"memberId": child, "nextDayEnabled": true, "nextDayAmount": 60,
			}, headers)
			if code != 200 || res["Status"] != float64(1) {
				t.Fatalf("stage credit: code=%d response=%v", code, res)
			}
			var savedAt time.Time
			if err := tx.Raw("SELECT updated_at FROM account_credit WHERE member_id = ?", child).Scan(&savedAt).Error; err != nil {
				t.Fatal(err)
			}
			local := savedAt.In(time.FixedZone("Asia/Shanghai", 8*3600))
			boundary := time.Date(local.Year(), local.Month(), local.Day()+1, 6, 0, 0, 0, local.Location())
			clock := boundary.Add(-7 * time.Hour)
			resetter := store.NewCreditResetter(tx)
			resetter.SetClock(func() time.Time { return clock })
			scan := func(at time.Time) {
				t.Helper()
				clock = at
				if _, err := resetter.ResetDue(context.Background()); err != nil {
					t.Fatal(err)
				}
			}
			check := func(memberCredit, memberBalance, parentBalance float64, pending bool, adjustments, resetLogs int64) {
				t.Helper()
				code, res := awPost(t, router, "/api/manage/account/credit-setting", map[string]any{"memberId": child}, headers)
				var wantAmount any
				if pending {
					wantAmount = float64(60)
				}
				if d, ok := res["Data"].(map[string]any); code != 200 || !ok ||
					d["credit"] != memberCredit || d["balance"] != memberBalance ||
					d["nextDayEnabled"] != pending || d["nextDayAmount"] != wantAmount {
					t.Fatalf("%s: readback=%v HTTP=%d", clock.Format("15:04:05"), res, code)
				}
				var balance float64
				if err := tx.Raw("SELECT balance FROM accounts WHERE member_id = ?", parent).Scan(&balance).Error; err != nil || balance != parentBalance {
					t.Fatalf("parent balance=%v err=%v want %v", balance, err, parentBalance)
				}
				if err := tx.Raw("SELECT balance FROM accounts WHERE member_id = ?", cash).Scan(&balance).Error; err != nil || balance != 37 {
					t.Fatalf("cash balance=%v err=%v", balance, err)
				}
				var count int64
				if err := tx.Table("balance_logs").Where("member_id IN ?", []int64{parent, child, cash}).Count(&count).Error; err != nil || count != resetLogs+2*adjustments {
					t.Fatalf("total ledger rows=%d err=%v want %d", count, err, resetLogs+2*adjustments)
				}
				if err := tx.Table("member_manage_logs").Where("member_id IN ?", []int64{parent, child, cash}).Count(&count).Error; err != nil || count != adjustments {
					t.Fatalf("audit rows=%d err=%v want %d", count, err, adjustments)
				}
				if adjustments > 0 {
					type entry struct {
						MemberID             int64
						ChangeType, RefID    string
						Amount, BalanceAfter float64
					}
					var entries []entry
					if err := tx.Table("balance_logs").Where("member_id IN ? AND change_type IN ?",
						[]int64{parent, child, cash}, []string{"credit_adjust", "credit_assign"}).Order("member_id").Find(&entries).Error; err != nil {
						t.Fatal(err)
					}
					ref := fmt.Sprintf("credit-next-day-%d-%s", child, boundary.Format("20060102"))
					if len(entries) != 2 || entries[0] != (entry{parent, "credit_assign", ref, 40, parentBalance}) ||
						entries[1] != (entry{child, "credit_adjust", ref, -40, memberBalance}) {
						t.Fatalf("unexpected adjustment ledger: %+v", entries)
					}
					var audit struct{ Action, Operator, Detail string }
					wantDetail := ref + " credit 100 -> 60; balance 87.25 -> 47.25"
					if err := tx.Table("member_manage_logs").Where("member_id = ?", child).Take(&audit).Error; err != nil ||
						audit.Action != "credit_next_day" || audit.Operator != "system" || audit.Detail != wantDetail {
						t.Fatalf("incorrect adjustment audit: got %+v err=%v, want credit_next_day/system/%q", audit, err, wantDetail)
					}
					var consumed bool
					if err := tx.Raw(`SELECT NOT next_day_enabled AND next_day_amount = 0 AND amount = 60 AND balance = 47.25
						FROM account_credit WHERE member_id = ? AND balance_group = 1`, child).Scan(&consumed).Error; err != nil || !consumed {
						t.Fatalf("pending row not consumed: consumed=%t err=%v", consumed, err)
					}
				}
				t.Logf("%s: credit/balance=%.0f/%.2f parent=%.2f cash=%.2f pending=%t resets=%d adjustments=%d", clock.Format("2006-01-02 15:04:05"), memberCredit, memberBalance, parentBalance, balance, pending, resetLogs, adjustments)
			}

			scan(clock)
			check(100, 80, 880, true, 0, 0)
			scan(boundary.Add(-6 * time.Hour))
			check(100, 100, 900, true, 0, 2)
			// A post-midnight balance change must survive the scheduled adjustment.
			if err := tx.Exec("UPDATE accounts SET balance = 87.25 WHERE member_id = ?", child).Error; err != nil {
				t.Fatal(err)
			}
			scan(boundary.Add(-time.Second))
			check(100, 87.25, 900, true, 0, 2)
			if scenario == "missed-day" {
				scan(boundary.AddDate(0, 0, 1))
				check(100, 100, 900, true, 0, 3)
				return
			}
			if scenario == "first-scan-after-boundary" {
				scan(boundary.Add(time.Minute))
				check(60, 47.25, 940, false, 1, 2)
				return
			}
			if scenario == "audit-failure" {
				if err := tx.Exec(`ALTER TABLE member_manage_logs ADD CONSTRAINT test_refuse_next_day_audit
					CHECK (action <> 'credit_next_day') NOT VALID`).Error; err != nil {
					t.Fatal(err)
				}
				clock = boundary
				if _, err := resetter.ResetDue(context.Background()); err == nil || !strings.Contains(err.Error(), "test_refuse_next_day_audit") {
					t.Fatalf("expected a rejected audit insert, got %v", err)
				}
				check(100, 87.25, 900, true, 0, 2)
				return
			}
			for _, at := range []time.Time{boundary, boundary, boundary.Add(time.Minute)} {
				scan(at)
				check(60, 47.25, 940, false, 1, 2)
			}
		})
	}
}
