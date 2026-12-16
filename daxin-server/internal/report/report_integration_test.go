package report

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http/httptest"
	"os"
	"strconv"
	"testing"
	"time"

	"daxin-server/internal/bet"
	"daxin-server/internal/config"
	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func reportDB(t *testing.T) *gorm.DB {
	t.Helper()
	if os.Getenv("DAXIN_RUN_DB_TESTS") != "1" {
		t.Skip("set DAXIN_RUN_DB_TESTS=1 to run PostgreSQL integration test")
	}
	cfg := config.Load()
	db, err := gorm.Open(postgres.Open(cfg.DatabaseURL), &gorm.Config{})
	if err != nil {
		t.Skipf("PostgreSQL unavailable: %v", err)
	}
	return db
}

type testTree struct {
	lv1, agentB, agentC, memberB, memberC int64
}

func TestReportKeepsPlacementOwnershipAfterReparenting(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	tree := setupTree(t, tx)
	ctx := context.Background()
	s := NewService(tx)
	account := func(id int64) Account {
		t.Helper()
		a, err := s.Account(ctx, id)
		if err != nil {
			t.Fatal(err)
		}
		return a
	}
	at := time.Date(2026, 12, 10, 12, 0, 0, 0, reportLocation)
	d := decimal.NewFromInt
	oldID := placeBet(t, tx, tree.memberB, tree.agentB, 3, tree.lv1, d(10), d(-10), d(2), false, at)
	if err := tx.Exec(`UPDATE accounts SET parent_id = ? WHERE member_id = ?`, tree.agentC, tree.memberB).Error; err != nil {
		t.Fatal(err)
	}
	newID := placeBet(t, tx, tree.memberB, tree.agentC, 3, tree.lv1, d(24), d(12), d(2), true, at.Add(time.Minute))
	oldAgent, newAgent := account(tree.agentB), account(tree.agentC)
	q := Query{StartDate: "2026-12-10", EndDate: "2026-12-10", GameIDs: []int{2001}, SettleStatus: 1, PeriodNo: 20261210001}
	root, err := s.Summary(ctx, account(tree.lv1), q)
	if err != nil || root.RecordCount != 2 {
		t.Fatalf("root report: %+v err=%v", root, err)
	}
	if total := root.DataList[3]; total.BetCount != 2 || !decimal.Decimal(total.BetMoney).Equal(d(34)) {
		t.Errorf("root total: bets=%d stake=%s", total.BetCount, decimal.Decimal(total.BetMoney))
	}
	for i, tc := range []struct {
		viewer            Account
		id, stake, result int64
	}{{oldAgent, oldID, 10, 5}, {newAgent, newID, 24, -6}} {
		branch := root.DataList[i]
		if branch.ChildId != tc.viewer.MemberID || branch.BetCount != 1 || !decimal.Decimal(branch.BetMoney).Equal(d(tc.stake)) {
			t.Errorf("branch %d: id=%d bets=%d stake=%s; want one bet of %d", i, branch.ChildId, branch.BetCount, decimal.Decimal(branch.BetMoney), tc.stake)
		}
		if !decimal.Decimal(branch.ChildHoldMoneyTurnOver).Equal(d(tc.stake / 2)) {
			t.Errorf("branch %d child turnover = %s; want %d", i, decimal.Decimal(branch.ChildHoldMoneyTurnOver), tc.stake/2)
		}
		lineQuery := q
		lineQuery.ParentID, lineQuery.ChildType = tc.viewer.MemberID, ChildTypeLine
		line, err := s.Summary(ctx, account(tree.lv1), lineQuery)
		if err != nil || line.DataList[0].BetCount != 1 || !decimal.Decimal(line.DataList[0].BetMoney).Equal(d(tc.stake)) {
			t.Errorf("line %d does not reconcile: %v", i, err)
		}
		members, err := s.Summary(ctx, tc.viewer, q)
		if err != nil || members.RecordCount == 0 || members.DataList[0].ChildId != tree.memberB ||
			members.DataList[0].BetCount != 1 || !decimal.Decimal(members.DataList[0].BetMoney).Equal(d(tc.stake)) {
			t.Errorf("direct member row %d does not reconcile: %v", i, err)
		}
		memberQuery := q
		memberQuery.ParentID = tree.memberB
		daily, err := s.MemberSummary(ctx, tc.viewer, memberQuery)
		if err != nil || daily.RecordCount != 1 || daily.DataList[0].BetCount != 1 || !decimal.Decimal(daily.DataList[0].BetMoney).Equal(d(tc.stake)) {
			t.Errorf("daily %d does not reconcile: %v", i, err)
		}
		detail, err := s.BetDetail(ctx, tc.viewer, memberQuery)
		if err != nil || detail.RecordCount != 1 {
			t.Errorf("detail %d: want one visible bet, got %+v, err=%v", i, detail, err)
			continue
		}
		r := detail.DataList[0]
		if r.BetId != tc.id || r.Parents[7].Id != tc.viewer.MemberID || !decimal.Decimal(r.YourResultResultMoney).Equal(d(tc.result)) {
			t.Errorf("detail %d: bet=%d owner=%d share result=%s", i, r.BetId, r.Parents[7].Id, decimal.Decimal(r.YourResultResultMoney))
		}
		memberQuery.BranchID = tc.viewer.MemberID
		c, _ := gin.CreateTestContext(httptest.NewRecorder())
		c.Request = httptest.NewRequest("GET", fmt.Sprintf(
			"/Report/GetReportBetDetail?parentid=%d&branchid=%d&startDate=%s&endDate=%s&gameIds=2001&periodNo=%d",
			tree.memberB, tc.viewer.MemberID, q.StartDate, q.EndDate, q.PeriodNo), nil)
		scoped, err := s.BetDetail(ctx, account(tree.lv1), parseQuery(c))
		if err != nil || scoped.RecordCount != 1 || scoped.DataList[0].BetId != tc.id {
			t.Errorf("common ancestor branch drill-down %d does not reconcile: %v", i, err)
		}
		scopedDaily, err := s.MemberSummary(ctx, account(tree.lv1), memberQuery)
		if err != nil || scopedDaily.RecordCount != 1 || scopedDaily.DataList[0].BetCount != 1 ||
			!decimal.Decimal(scopedDaily.DataList[0].BetMoney).Equal(d(tc.stake)) {
			t.Errorf("common ancestor branch daily %d does not reconcile: %v", i, err)
		}
	}
	mismatch := q
	mismatch.ParentID, mismatch.BranchID = tree.memberB, tree.agentC
	if data, err := s.BetDetail(ctx, oldAgent, mismatch); err != nil || data.RecordCount != 0 {
		t.Errorf("branch filter must not grant visibility into the new line: %v", err)
	}

	// The old share is still level 3 when the same agent's current level changes.
	if err := tx.Exec(`UPDATE accounts SET member_level = 4 WHERE member_id = ?`, tree.agentB).Error; err != nil {
		t.Fatal(err)
	}
	root, err = s.Summary(ctx, account(tree.lv1), q)
	if err != nil || root.DataList[0].ChildId != tree.agentB || root.DataList[0].ChildLevel != 3 {
		t.Errorf("historical branch level lost: %v", err)
	}
	q.ParentID = tree.memberB
	detail, err := s.BetDetail(ctx, account(tree.agentB), q)
	if err != nil || detail.RecordCount != 1 || !decimal.Decimal(detail.DataList[0].YourResultResultMoney).Equal(d(5)) {
		t.Errorf("historical viewer level lost: %v", err)
	}
}

func TestReportKeepsPlacementOwnershipAfterMovingAgentLine(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	oldTree := setupTree(t, tx)
	newTree := setupTree(t, tx)
	ctx := context.Background()
	s := NewService(tx)
	at := time.Date(2026, 12, 10, 12, 0, 0, 0, reportLocation)
	d := decimal.NewFromInt
	oldID := placeBet(t, tx, oldTree.memberB, oldTree.agentB, 3, oldTree.lv1, d(10), d(-10), d(2), false, at)
	if err := tx.Exec(`UPDATE accounts SET parent_id = ?, member_level = 4 WHERE member_id = ?`, newTree.lv1, oldTree.agentB).Error; err != nil {
		t.Fatal(err)
	}
	newID := placeBet(t, tx, oldTree.memberB, oldTree.agentB, 4, newTree.lv1, d(24), d(12), d(2), true, at.Add(time.Minute))

	checkPath := func(t *testing.T, path PathInfo, root int64, level int, member bool) {
		t.Helper()
		wantIDs, wantLevels := []int64{root, oldTree.agentB}, []int{2, level}
		if member {
			wantIDs, wantLevels = append(wantIDs, oldTree.memberB), append(wantLevels, LevelMember)
		}
		if len(path.NodeList) != len(wantIDs) {
			t.Fatalf("historical path: got %d nodes, want %d", len(path.NodeList), len(wantIDs))
		}
		for i, node := range path.NodeList {
			if node.NodeId != wantIDs[i] || node.NodeLevel != wantLevels[i] {
				t.Errorf("historical path node %d: got id=%d level=%d, want id=%d level=%d",
					i, node.NodeId, node.NodeLevel, wantIDs[i], wantLevels[i])
			}
		}
	}
	q := Query{StartDate: "2026-12-10", EndDate: "2026-12-10", GameIDs: []int{2001}, SettleStatus: 1, PeriodNo: 20261210001}
	for _, tc := range []struct {
		name               string
		root, betID, stake int64
		level              int
	}{
		{"old root", oldTree.lv1, oldID, 10, 3},
		{"new root", newTree.lv1, newID, 24, 4},
	} {
		t.Run(tc.name, func(t *testing.T) {
			viewer, err := s.Account(ctx, tc.root)
			if err != nil {
				t.Fatal(err)
			}
			root, err := s.Summary(ctx, viewer, q)
			if err != nil || root.RecordCount == 0 {
				t.Fatalf("root report: %+v, err=%v", root, err)
			}
			total := root.DataList[len(root.DataList)-1]
			if total.BetCount != 1 || !decimal.Decimal(total.BetMoney).Equal(d(tc.stake)) {
				t.Fatalf("root total: count=%d stake=%s, want one bet of %d", total.BetCount, decimal.Decimal(total.BetMoney), tc.stake)
			}
			var branch SummaryRow
			for _, row := range root.DataList[:root.RecordCount] {
				if row.ChildId == oldTree.agentB {
					branch = row
					break
				}
			}
			if branch.BetCount != 1 || branch.ChildLevel != tc.level {
				t.Fatalf("agent line: count=%d level=%d, want one bet at level %d", branch.BetCount, branch.ChildLevel, tc.level)
			}
			lineQuery := q
			lineQuery.ParentID, lineQuery.ChildType = oldTree.agentB, ChildTypeLine
			lineQuery.BranchID, lineQuery.BranchLevel = branch.ChildId, branch.ChildLevel
			line, err := s.Summary(ctx, viewer, lineQuery)
			if err != nil || line.RecordCount != 1 || line.ParentLevel != tc.level ||
				line.DataList[0].BetCount != 1 || !decimal.Decimal(line.DataList[0].BetMoney).Equal(d(tc.stake)) {
				t.Fatalf("line report: %+v, err=%v", line, err)
			}
			checkPath(t, line.PathInfo, tc.root, tc.level, false)
			memberQuery := lineQuery
			memberQuery.ParentID, memberQuery.ChildType = oldTree.memberB, ChildTypeMember
			daily, err := s.MemberSummary(ctx, viewer, memberQuery)
			if err != nil || daily.RecordCount != 1 || daily.DataList[0].BetCount != 1 ||
				!decimal.Decimal(daily.DataList[0].BetMoney).Equal(d(tc.stake)) {
				t.Fatalf("daily report: %+v, err=%v", daily, err)
			}
			checkPath(t, daily.PathInfo, tc.root, tc.level, true)
			detail, err := s.BetDetail(ctx, viewer, memberQuery)
			if err != nil || detail.RecordCount != 1 || detail.DataList[0].BetId != tc.betID {
				t.Fatalf("bet detail: %+v, err=%v", detail, err)
			}
			checkPath(t, detail.PathInfo, tc.root, tc.level, true)
			memberQuery.Admin = true
			company, err := s.BetDetail(ctx, CompanyViewer(), memberQuery)
			if err != nil || company.RecordCount != 1 || company.DataList[0].BetId != tc.betID {
				t.Fatalf("company detail does not match selected branch: %v", err)
			}
			checkPath(t, company.PathInfo, tc.root, tc.level, true)
			if last := company.PathInfo.NodeList[2]; last.IsLink != 1 || last.ChildType != ChildTypeMember {
				t.Errorf("company detail cannot return to the selected member's daily report: %+v", last)
			}
		})
	}
	q.Admin, q.ParentID = true, oldTree.memberB
	ambiguous, err := s.BetDetail(ctx, CompanyViewer(), q)
	if err != nil || ambiguous.RecordCount != 2 || len(ambiguous.PathInfo.NodeList) != 0 {
		t.Fatalf("unscoped result must not claim either of its two paths: %v", err)
	}
	q.BranchID, q.BranchLevel, q.GameIDs = oldTree.agentB, 3, []int{2300}
	empty, err := s.BetDetail(ctx, CompanyViewer(), q)
	if err != nil || empty.RecordCount != 0 || len(empty.PathInfo.NodeList) != 0 {
		t.Fatalf("filtered-out snapshots must not supply breadcrumb nodes: %v", err)
	}
}

func TestRIZ1482SameRootLayerDrilldown(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	if tx.Error != nil {
		t.Fatal(tx.Error)
	}
	tr := setupTree(t, tx)
	ctx := context.Background()
	s := NewService(tx)
	d := decimal.NewFromInt
	at := time.Date(2026, 12, 10, 12, 0, 0, 0, reportLocation)
	oldID := placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, d(10), d(-10), d(2), false, at)
	if err := tx.Exec("UPDATE accounts SET member_level = 4 WHERE member_id = ?", tr.agentB).Error; err != nil {
		t.Fatal(err)
	}
	newID := placeBet(t, tx, tr.memberB, tr.agentB, 4, tr.lv1, d(24), d(12), d(2), true, at.Add(time.Minute))
	viewer, err := s.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	query := func(parentID int64, filters string) Query {
		c, _ := gin.CreateTestContext(httptest.NewRecorder())
		c.Request = httptest.NewRequest("GET", fmt.Sprintf(
			"/Report/GetReportSummary?startDate=2026-12-10&endDate=2026-12-10&gameIds=2001&periodNo=20261210001&parentid=%d%s",
			parentID, filters), nil)
		return parseQuery(c)
	}
	parent, err := s.Summary(ctx, viewer, query(0, ""))
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		level        int
		stake, betID int64
	}{{3, 10, oldID}, {4, 24, newID}} {
		t.Run(fmt.Sprintf("level-%d", tc.level), func(t *testing.T) {
			var row SummaryRow
			for _, r := range parent.DataList[:parent.RecordCount] {
				if r.ChildId == tr.agentB && r.ChildLevel == tc.level {
					row = r
					break
				}
			}
			if row.BetCount != 1 || !decimal.Decimal(row.BetMoney).Equal(d(tc.stake)) {
				t.Fatalf("root row: count=%d stake=%s; want one bet of %d", row.BetCount, decimal.Decimal(row.BetMoney), tc.stake)
			}
			branch := fmt.Sprintf("&branchid=%d", row.ChildId)
			selected := branch + fmt.Sprintf("&branchlevel=%d", row.ChildLevel)
			for _, qs := range []string{
				branch + fmt.Sprintf("&childtype=1&childlevel=%d", row.ChildLevel),
				selected + "&childtype=1&childlevel=3",
				selected + "&childtype=2&childlevel=11",
			} {
				line, err := s.Summary(ctx, viewer, query(row.ChildId, qs))
				if err != nil || line.RecordCount != 1 {
					t.Errorf("line%s: expected one row; err=%v", qs, err)
					continue
				}
				got := line.DataList[0]
				if line.ParentLevel != row.ChildLevel || got.BetCount != row.BetCount || !decimal.Decimal(got.BetMoney).Equal(decimal.Decimal(row.BetMoney)) {
					t.Errorf("line%s: level=%d count=%d stake=%s; want level=%d count=1 stake=%d", qs,
						line.ParentLevel, got.BetCount, decimal.Decimal(got.BetMoney), tc.level, tc.stake)
				}
			}
			member := query(tr.memberB, selected+"&childlevel=11")
			daily, err := s.MemberSummary(ctx, viewer, member)
			if err != nil || daily.RecordCount != 1 || daily.DataList[0].BetCount != 1 ||
				!decimal.Decimal(daily.DataList[0].BetMoney).Equal(d(tc.stake)) {
				t.Errorf("daily: expected one bet of %d, got %+v; err=%v", tc.stake, daily, err)
			}
			detail, err := s.BetDetail(ctx, viewer, member)
			if err != nil || detail.RecordCount != 1 || detail.DataList[0].BetId != tc.betID ||
				!decimal.Decimal(detail.DataList[0].BetMoney).Equal(d(tc.stake)) {
				t.Errorf("detail: expected only bet %d of %d, got %+v; err=%v", tc.betID, tc.stake, detail, err)
			}
		})
	}
	// An ID-only request retains its original whole-line meaning.
	whole, err := s.Summary(ctx, viewer, query(tr.agentB, fmt.Sprintf("&branchid=%d&childtype=1", tr.agentB)))
	if err != nil || whole.RecordCount != 1 || whole.DataList[0].BetCount != 2 ||
		!decimal.Decimal(whole.DataList[0].BetMoney).Equal(d(34)) {
		t.Errorf("unqualified line: expected both bets of 34 total, got %+v; err=%v", whole, err)
	}
}

func TestRIZ1482MixedSnapshotDrilldown(t *testing.T) {
	tx := reportDB(t).Begin()
	if tx.Error != nil {
		t.Fatal(tx.Error)
	}
	defer tx.Rollback()
	tree := setupTree(t, tx)
	ctx := context.Background()
	s := NewService(tx)
	d := decimal.NewFromInt
	at := time.Date(2026, 12, 10, 12, 0, 0, 0, reportLocation)
	old := placeBet(t, tx, tree.memberB, tree.agentB, 3, tree.lv1, d(7), d(-7), d(2), false, at)
	if err := tx.Exec("UPDATE accounts SET member_level = 4 WHERE member_id = ?", tree.agentB).Error; err != nil {
		t.Fatal(err)
	}
	current := placeBet(t, tx, tree.memberB, tree.agentB, 4, tree.lv1, d(10), d(-10), d(2), false, at)
	missing := placeBet(t, tx, tree.memberB, tree.agentB, 4, tree.lv1, d(24), d(-24), d(2), false, at)
	if err := tx.Exec("DELETE FROM bet_shares WHERE bet_id = ?", missing).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec("UPDATE bets SET period_no = '20261210002' WHERE id = ?", missing).Error; err != nil {
		t.Fatal(err)
	}
	agent, err := s.Account(ctx, tree.lv1)
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		name   string
		viewer Account
		admin  bool
		branch int64
		level  int
		count  int64
		stake  int64
	}{
		{"agent-current-level", agent, false, tree.agentB, 4, 2, 34},
		{"agent-historical-level", agent, false, tree.agentB, 3, 1, 7},
		{"company", CompanyViewer(), true, tree.lv1, 2, 3, 41},
	} {
		t.Run(tc.name, func(t *testing.T) {
			query := func(parentID int64, filters string) Query {
				c, _ := gin.CreateTestContext(httptest.NewRecorder())
				c.Request = httptest.NewRequest("GET", fmt.Sprintf(
					"/Report/GetReportSummary?startDate=2026-12-10&endDate=2026-12-10&gameIds=2001&parentid=%d%s",
					parentID, filters), nil)
				q := parseQuery(c)
				q.Admin = tc.admin
				return q
			}
			overview, err := s.Summary(ctx, tc.viewer, query(0, ""))
			if err != nil {
				t.Fatal(err)
			}
			wantMissing := int64(1)
			if tc.level == 3 {
				wantMissing = 0
			}
			assertLine := func(label string, row SummaryRow) {
				t.Helper()
				if row.BetCount != int(tc.count) || !decimal.Decimal(row.BetMoney).Equal(d(tc.stake)) || row.MissingShareSnapshotCount != wantMissing {
					t.Errorf("%s: count=%d stake=%s missing=%d; want %d/%d/%d", label,
						row.BetCount, decimal.Decimal(row.BetMoney), row.MissingShareSnapshotCount, tc.count, tc.stake, wantMissing)
				}
			}
			var source SummaryRow
			for _, row := range overview.DataList[:overview.RecordCount] {
				if row.ChildId == tc.branch && row.ChildLevel == tc.level {
					source = row
				}
			}
			assertLine("overview", source)
			// Even an explicit diagnostic request cannot put the missing bet in the old level.
			filters := fmt.Sprintf("&branchid=%d&branchlevel=%d&includeMissingSnapshot=1", tc.branch, tc.level)
			line, err := s.Summary(ctx, tc.viewer, query(tc.branch, filters+"&childtype=1"))
			if err != nil {
				t.Fatal(err)
			}
			assertLine("line", line.DataList[0])
			daily, err := s.MemberSummary(ctx, tc.viewer, query(tree.memberB, filters))
			if err != nil || daily.RecordCount != 1 || daily.DataList[0].BetCount != int(tc.count) ||
				!decimal.Decimal(daily.DataList[0].BetMoney).Equal(d(tc.stake)) ||
				daily.DataList[0].MissingShareSnapshotCount != wantMissing || daily.DataList[2].MissingShareSnapshotCount != wantMissing {
				t.Errorf("daily: %+v; err=%v", daily, err)
			}
			detail, err := s.BetDetail(ctx, tc.viewer, query(tree.memberB, filters))
			if err != nil {
				t.Fatal(err)
			}
			wantIDs := map[int64]int64{old: 0}
			if tc.level == 4 {
				wantIDs = map[int64]int64{current: 0, missing: 1}
			}
			if tc.admin {
				wantIDs[current], wantIDs[missing] = 0, 1
			}
			for _, row := range detail.DataList[:detail.RecordCount] {
				if marker, ok := wantIDs[row.BetId]; !ok || marker != row.MissingShareSnapshotCount {
					t.Errorf("unexpected bet %d (missing=%d)", row.BetId, row.MissingShareSnapshotCount)
				}
				if row.MissingShareSnapshotCount == 1 {
					for _, parent := range row.Parents {
						if parent.Id != 0 {
							t.Errorf("diagnostic bet has a snapshot owner: %+v", parent)
						}
					}
					if !decimal.Decimal(row.YourResultResultMoney).IsZero() {
						t.Error("diagnostic bet inherited an orphan share result")
					}
				}
				delete(wantIDs, row.BetId)
			}
			if len(wantIDs) != 0 {
				t.Errorf("detail missing bet IDs: %v", wantIDs)
			}
			if tc.admin {
				if len(detail.PathInfo.NodeList) != 0 {
					t.Error("two different snapshot paths must not produce a single breadcrumb")
				}
			} else {
				nodes := detail.PathInfo.NodeList
				if len(nodes) != 3 || nodes[1].NodeId != tc.branch || nodes[1].NodeLevel != tc.level {
					t.Errorf("breadcrumb does not preserve the selected snapshot: %+v", nodes)
				}
			}
			diagnostic, err := s.BetDetail(ctx, tc.viewer, query(tree.memberB, filters+"&periodNo=20261210002"))
			if err != nil || diagnostic.RecordCount != int(wantMissing) || len(diagnostic.PathInfo.NodeList) != 0 {
				t.Errorf("diagnostic-only period must not invent a historical path: %+v; err=%v", diagnostic, err)
			}
			pure, err := s.BetDetail(ctx, tc.viewer, query(tree.memberB,
				fmt.Sprintf("&branchid=%d&branchlevel=%d", tc.branch, tc.level)))
			if err != nil || pure.RecordCount != int(tc.count-wantMissing) {
				t.Errorf("snapshot-only drill-down: %+v; err=%v", pure, err)
			}
			t.Logf("row and scoped drill-down: count=%d stake=%s missing=%d",
				line.DataList[0].BetCount, decimal.Decimal(line.DataList[0].BetMoney), line.DataList[0].MissingShareSnapshotCount)
		})
	}
	q := Query{ParentID: tree.memberB, BranchID: tree.agentB, BranchLevel: 4, IncludeMissingSnapshot: true,
		StartDate: "2026-12-10", EndDate: "2026-12-10", SettleStatus: 1}
	sibling, err := s.Account(ctx, tree.agentC)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := s.BetDetail(ctx, sibling, q); !errors.Is(err, ErrForbidden) {
		t.Errorf("diagnostic request from unrelated line: want forbidden, got %v", err)
	}
	q.Admin, q.BranchID, q.BranchLevel = true, tree.agentC, 3
	other, err := s.BetDetail(ctx, CompanyViewer(), q)
	if err != nil || other.RecordCount != 0 {
		t.Errorf("unrelated branch must not include the missing snapshot: %+v; err=%v", other, err)
	}
	former, err := s.Account(ctx, tree.agentB)
	if err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec("UPDATE accounts SET parent_id = ? WHERE member_id = ?", tree.agentC, tree.memberB).Error; err != nil {
		t.Fatal(err)
	}
	q.Admin, q.BranchID, q.BranchLevel = false, tree.agentB, 4
	historical, err := s.BetDetail(ctx, former, q)
	if err != nil || historical.RecordCount != 1 || historical.DataList[0].BetId != current {
		t.Errorf("former upper line must retain only its snapshot bet: %+v; err=%v", historical, err)
	}
}

func TestReportDistinguishesMissingShareSnapshotFromZero(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	tree := setupTree(t, tx)
	at := time.Date(2026, 12, 10, 12, 0, 0, 0, reportLocation)
	placeBet(t, tx, tree.memberB, tree.agentB, 3, tree.lv1, decimal.NewFromInt(10), decimal.Zero, decimal.Zero, false, at)
	missingID := placeBet(t, tx, tree.memberC, tree.agentC, 3, tree.lv1, decimal.NewFromInt(10), decimal.Zero, decimal.Zero, false, at)
	for _, table := range []string{"bet_share_results", "bet_shares"} {
		if err := tx.Exec("DELETE FROM "+table+" WHERE bet_id = ?", missingID).Error; err != nil {
			t.Fatal(err)
		}
	}
	assertJSON := func(row any, field, amountField, wantMarker, wantAmount string) {
		t.Helper()
		raw, err := json.Marshal(row)
		if err != nil {
			t.Fatal(err)
		}
		var fields map[string]json.RawMessage
		if err := json.Unmarshal(raw, &fields); err != nil {
			t.Fatal(err)
		}
		if string(fields[field]) != wantMarker || string(fields[amountField]) != wantAmount {
			t.Errorf("%s=%s, %s=%s; want %q, %s", field, fields[field], amountField, fields[amountField], wantMarker, wantAmount)
		}
	}
	s := NewService(tx)
	ctx := context.Background()
	viewer, err := s.Account(ctx, tree.lv1)
	if err != nil {
		t.Fatal(err)
	}
	q := Query{StartDate: "2026-12-10", EndDate: "2026-12-10", SettleStatus: 1}
	summary, err := s.Summary(ctx, viewer, q)
	if err != nil || len(summary.DataList) != 4 {
		t.Fatalf("summary: %+v err=%v", summary, err)
	}
	for _, row := range summary.DataList {
		if row.ChildId == tree.agentB {
			assertJSON(row, "MissingShareSnapshotCount", "ParentOddsDiffMoney", "", "0")
		} else {
			assertJSON(row, "MissingShareSnapshotCount", "ParentOddsDiffMoney", "1", "0")
		}
	}
	for _, tc := range []struct {
		member             int64
		wantMarker, amount string
	}{
		{tree.memberB, "", "0"},
		{tree.memberC, "1", "0"},
	} {
		q.ParentID = tc.member
		detail, err := s.BetDetail(ctx, viewer, q)
		if err != nil || len(detail.DataList) != 3 {
			t.Fatalf("detail: %+v err=%v", detail, err)
		}
		for _, row := range detail.DataList {
			assertJSON(row, "MissingShareSnapshotCount", "YourResultResultMoney", tc.wantMarker, tc.amount)
		}
	}

	t.Run("paged footers", func(t *testing.T) {
		q.ParentID = 0
		q.PageSize = 1
		for page := 1; page <= 2; page++ {
			q.PageIndex = page
			result, err := s.Summary(ctx, viewer, q)
			if err != nil || result.PageCount != 2 || len(result.DataList) != 3 {
				t.Fatalf("summary page %d: %+v err=%v", page, result, err)
			}
			want := ""
			if result.DataList[0].ChildId == tree.agentC {
				want = "1"
			}
			for i, marker := range []string{want, want, "1"} {
				assertJSON(result.DataList[i], "MissingShareSnapshotCount", "ParentOddsDiffMoney", marker, "0")
			}
		}

		placeBet(t, tx, tree.memberC, tree.agentC, 3, tree.lv1, decimal.NewFromInt(10), decimal.Zero, decimal.Zero, false, at.Add(-time.Minute))
		q.ParentID = tree.memberC
		for page := 1; page <= 2; page++ {
			q.PageIndex = page
			result, err := s.BetDetail(ctx, viewer, q)
			if err != nil || result.PageCount != 2 || len(result.DataList) != 3 {
				t.Fatalf("detail page %d: %+v err=%v", page, result, err)
			}
			want := ""
			if page == 1 {
				want = "1"
			}
			for i, marker := range []string{want, want, "1"} {
				assertJSON(result.DataList[i], "MissingShareSnapshotCount", "YourResultResultMoney", marker, "0")
			}
		}
	})

	t.Run("orphan result is not owned", func(t *testing.T) {
		if err := tx.Exec(`INSERT INTO bet_share_results (bet_id, level, result_money, profit)
			VALUES (?, 2, 99, 99)`, missingID).Error; err != nil {
			t.Fatal(err)
		}
		if err := tx.Exec(`UPDATE bets SET period_no = '20261210002' WHERE id = ?`, missingID).Error; err != nil {
			t.Fatal(err)
		}
		q.PageSize, q.PageIndex = 100, 1
		q.ParentID, q.PeriodNo = 0, 20261210002
		summary, err := s.Summary(ctx, viewer, q)
		if err != nil || summary.RecordCount != 2 {
			t.Fatalf("summary: %v", err)
		}
		assertJSON(summary.DataList[1], "MissingShareSnapshotCount", "ParentProfitMoney", "1", "0")
		q.ParentID = tree.memberC
		detail, err := s.BetDetail(ctx, viewer, q)
		if err != nil || detail.RecordCount != 1 || detail.DataList[0].BetId != missingID {
			t.Fatalf("detail: %v", err)
		}
		assertJSON(detail.DataList[0], "MissingShareSnapshotCount", "YourResultResultMoney", "1", "0")
	})
}

func setupTree(t *testing.T, tx *gorm.DB) testTree {
	t.Helper()
	suffix := time.Now().UnixNano()
	seq := 0
	insert := func(level int, parentID int64) int64 {
		var id int64
		seq++
		name := fmt.Sprintf("rp%d_%d_%d", level, suffix, seq)
		err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error
		if err != nil {
			t.Fatalf("insert account level %d: %v", level, err)
		}
		return id
	}
	tr := testTree{}
	tr.lv1 = insert(2, 0)
	tr.agentB = insert(3, tr.lv1)
	tr.agentC = insert(3, tr.lv1)
	tr.memberB = insert(11, tr.agentB)
	tr.memberC = insert(11, tr.agentC)
	return tr
}

type reportDrawProvider struct {
	period *draw.Period
	result *draw.Result
}

func (p *reportDrawProvider) CurrentPeriod(context.Context, int) (*draw.Period, error) {
	return p.period, nil
}

func (p *reportDrawProvider) Result(context.Context, int, string) (*draw.Result, error) {
	return p.result, nil
}

// placeBet 用产品自身的占成/分账核心生成快照并落库（语义已由黄金数据验证）。
func placeBet(t *testing.T, tx *gorm.DB, memberID, parentID int64, parentLevel int, lv1ID int64,
	stake, result decimal.Decimal, memberWater decimal.Decimal, win bool, createdAt time.Time) int64 {
	t.Helper()
	chain := []bet.ShareNode{
		{MemberID: memberID, Level: bet.LevelMember, WaterRate: memberWater, Odds: decimal.RequireFromString("1.9")},
		{MemberID: parentID, Level: parentLevel, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: lv1ID, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatalf("ComputeShares: %v", err)
	}
	// 修正：lv1 行应指向真实 lv1 账户，这里由调用方保证 parentID 层级行可用
	var betID int64
	waterMoney := stake.Mul(memberWater).Div(decimal.NewFromInt(100))
	payout := stake.Add(result) // result 是会员净输赢；result_money 才是含本金派彩/退款
	err = tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds, bet_money,
			total_money, water_rate, settle_status, result_status, result_money, water_money, profit_money, net_profit_money, created_at)
		VALUES (?, 2001, '20261210001', 201302, 21002, 1.9, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
		RETURNING id`,
		memberID, stake, stake, memberWater, resultStatus(win), payout, waterMoney, result, result.Add(waterMoney), createdAt).Scan(&betID).Error
	if err != nil {
		t.Fatalf("insert bet: %v", err)
	}
	for _, s := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`,
			betID, s.Level, s.MemberID, s.HoldRate, s.UpperHoldSum, s.WaterRate, s.Odds).Error; err != nil {
			t.Fatalf("insert share: %v", err)
		}
	}
	results := bet.ComputeShareResults(uint64(betID), shares, stake, result, memberWater, win)
	for _, r := range results {
		if err := tx.Exec(`INSERT INTO bet_share_results (bet_id, level, result_money, water_money, commission_diff,
				odds_diff, profit, total_profit, hold_turnover, profit_turnover)
			VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
			betID, r.Level, r.ResultMoney, r.WaterMoney, r.CommissionDiff, r.OddsDiff, r.Profit, r.TotalProfit,
			r.HoldTurnover, r.ProfitTurnover).Error; err != nil {
			t.Fatalf("insert share result: %v", err)
		}
	}
	return betID
}

// placeUnsettledBet 落一笔未结注：有占成快照，没有结算结果。金额盈亏保持 0。
func placeUnsettledBet(t *testing.T, tx *gorm.DB, memberID, parentID int64, parentLevel int, lv1ID int64,
	stake decimal.Decimal, memberWater decimal.Decimal, createdAt time.Time) int64 {
	t.Helper()
	chain := []bet.ShareNode{
		{MemberID: memberID, Level: bet.LevelMember, WaterRate: memberWater, Odds: decimal.RequireFromString("1.9")},
		{MemberID: parentID, Level: parentLevel, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: lv1ID, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatalf("ComputeShares: %v", err)
	}
	var betID int64
	err = tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds, bet_money,
			total_money, water_rate, settle_status, result_status, result_money, water_money, profit_money, net_profit_money, created_at)
		VALUES (?, 2001, '20261210001', 201302, 21002, 1.9, ?, ?, ?, 0, '', 0, 0, 0, 0, ?)
		RETURNING id`,
		memberID, stake, stake, memberWater, createdAt).Scan(&betID).Error
	if err != nil {
		t.Fatalf("insert unsettled bet: %v", err)
	}
	for _, s := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`,
			betID, s.Level, s.MemberID, s.HoldRate, s.UpperHoldSum, s.WaterRate, s.Odds).Error; err != nil {
			t.Fatalf("insert share: %v", err)
		}
	}
	return betID
}

func resultStatus(win bool) string {
	if win {
		return "赢"
	}
	return "输"
}

// todayRange 返回当前业务日（04:00 边界）：与 parseRange 的业务日口径一致，
// 避免测试在 00:00-04:00 运行时时区边界导致样本落到区间外。
func todayRange() (string, string) {
	today := businessReportDay(time.Now())
	return today, today
}

func TestAgentReportReturnPathIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()
	today := time.Now()
	now := time.Date(today.Year(), today.Month(), today.Day(), 12, 0, 0, 0, today.Location())
	day := now.Format("2006-01-02")
	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(-2),
		decimal.NewFromInt(2), false, now)
	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	q := Query{StartDate: day, EndDate: day, SettleStatus: 1, GameIDs: []int{2001}, ParentID: tr.memberB, ChildType: ChildTypeMember}
	daily, err := svc.MemberSummary(ctx, viewer, q)
	if err != nil || daily.RecordCount == 0 {
		t.Fatalf("daily report empty or failed: %v", err)
	}
	q.ChildType = ChildTypeMemberBet
	detail, err := svc.BetDetail(ctx, viewer, q)
	if err != nil || detail.RecordCount == 0 {
		t.Fatalf("detail report empty or failed: %v", err)
	}
	check := func(label string, path PathInfo, target int64, childType int) {
		t.Helper()
		var last PathNode
		for _, node := range path.NodeList {
			if node.IsLink == 1 {
				last = node
			}
		}
		if last.NodeId != target || last.ChildType != childType {
			t.Errorf("%s last link = %+v, want node %d type %d", label, last, target, childType)
		}
	}
	check("daily", daily.PathInfo, tr.agentB, ChildTypeLine)
	check("detail", detail.PathInfo, tr.memberB, ChildTypeMember)
}

func TestBetDetailBetWayProjection(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	now := time.Now()
	manualID := placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(-2),
		decimal.RequireFromString("2"), false, now)
	autoID := placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(2),
		decimal.RequireFromString("2"), true, now)

	// 真实站代理已结逐注契约：方式投生成注单 BetWay=2，手工单 BetWay=1。
	// waybet_bets 关联需要 setting/period 外键链。
	var settingID int64
	if err := tx.Raw(`INSERT INTO waybet_settings (member_id, game_id, kind, config, enabled)
		VALUES (?, 2001, 1, '{}', true) RETURNING id`, tr.memberB).Scan(&settingID).Error; err != nil {
		t.Fatalf("insert waybet setting: %v", err)
	}
	if err := tx.Exec(`INSERT INTO waybet_periods (setting_id, period_no) VALUES (?, '20261210001')`, settingID).Error; err != nil {
		t.Fatalf("insert waybet period: %v", err)
	}
	if err := tx.Exec(`INSERT INTO waybet_bets (bet_id, setting_id, period_no, revision) VALUES (?, ?, '20261210001', 1)`,
		autoID, settingID).Error; err != nil {
		t.Fatalf("insert waybet bet link: %v", err)
	}

	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	start, end := todayRange()
	data, err := svc.BetDetail(ctx, viewer, Query{StartDate: start, EndDate: end, SettleStatus: 1, ParentID: tr.memberB})
	if err != nil {
		t.Fatalf("BetDetail: %v", err)
	}
	ways := map[int64]int{}
	for _, row := range data.DataList {
		if row.BetId != 0 {
			ways[int64(row.BetId)] = row.BetWay
		}
	}
	if ways[manualID] != 1 {
		t.Errorf("manual bet %d BetWay = %d, want 1", manualID, ways[manualID])
	}
	if ways[autoID] != 2 {
		t.Errorf("waybet bet %d BetWay = %d, want 2（真实代理报表契约）", autoID, ways[autoID])
	}
}

func TestNestedBranchReconciliation(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	ctx := context.Background()
	svc := NewService(tx)
	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	insert := func(parent int64, level int) int64 {
		var id int64
		name := fmt.Sprintf("branch%d_%d", level, time.Now().UnixNano())
		if err := tx.Raw(`INSERT INTO accounts (account,nickname,member_level,parent_id,balance,handicap_id)
			VALUES (?,?,?,?,0,1) RETURNING member_id`, name, name, level, parent).Scan(&id).Error; err != nil {
			t.Fatal(err)
		}
		return id
	}
	sub := insert(tr.agentB, 4)
	nested := insert(sub, LevelMember)
	now := time.Now().In(reportLocation)
	noon := time.Date(now.Year(), now.Month(), now.Day(), 12, 0, 0, 0, reportLocation)
	day := noon.Format("2006-01-02")
	q := Query{StartDate: day, EndDate: day, SettleStatus: 1, GameIDs: []int{2001}}
	// Test membership independently of the settlement share fixtures.
	for _, row := range []struct{ member, amount int64 }{
		{tr.memberB, 10}, {tr.memberB, 20}, {tr.memberB, 40}, {nested, 30}, {tr.memberC, 100},
	} {
		if err := tx.Exec(`INSERT INTO bets (member_id,game_id,period_no,bet_no,market_type_id,odds,
			bet_money,total_money,water_rate,settle_status,result_status,result_money,water_money,profit_money,created_at)
			VALUES (?,2001,'20261210001',201302,21002,1.9,?,?,0,1,'输',0,0,0,?)`,
			row.member, row.amount, row.amount, noon).Error; err != nil {
			t.Fatal(err)
		}
	}
	read := func(q Query) *SummaryData {
		t.Helper()
		d, err := svc.Summary(ctx, viewer, q)
		if err != nil {
			t.Fatal(err)
		}
		return d
	}
	check := func(label string, r SummaryRow, id int64, kind, count int, amount int64) {
		t.Helper()
		t.Logf("%s id=%d type=%d bets=%d amount=%s", label, r.ChildId, r.ChildType, r.BetCount, decimal.Decimal(r.BetMoney))
		if r.ChildId != id || r.ChildType != kind || r.BetCount != count ||
			!decimal.Decimal(r.BetMoney).Equal(decimal.NewFromInt(amount)) {
			t.Errorf("%s: want id=%d type=%d bets=%d amount=%d", label, id, kind, count, amount)
		}
	}
	root := read(q)
	check("A", root.DataList[0], tr.agentB, ChildTypeLine, 4, 100)
	check("B", root.DataList[1], tr.agentC, ChildTypeLine, 1, 100)
	q.ParentID, q.ChildType = tr.agentB, ChildTypeLine
	line := read(q)
	check("line", line.DataList[0], tr.agentB, ChildTypeMemberAgg, 4, 100)
	q.ChildType, q.ChildLevel, q.PageSize = ChildTypeMemberAgg, line.ChildLevel, 1
	for page := 1; page <= 2; page++ {
		q.PageIndex = page
		data := read(q)
		if data.RecordCount != 2 || data.PageCount != 2 || len(data.DataList) != 3 {
			t.Fatalf("page %d: records=%d pages=%d rows=%d", page, data.RecordCount, data.PageCount, len(data.DataList))
		}
		id, count, money := tr.memberB, 3, int64(70)
		if page == 2 {
			id, count, money = nested, 1, 30
		}
		check("member", data.DataList[0], id, ChildTypeMember, count, money)
		check("subtotal", data.DataList[1], 0, 0, count, money)
		check("total", data.DataList[2], 0, 0, 4, 100)
	}
	q.PageIndex = 3
	if empty := read(q); len(empty.DataList) != 0 || empty.RecordCount != 2 {
		t.Fatal("out-of-range page should have no footer")
	}
	q.PageIndex, q.GameIDs = 1, []int{2300}
	if empty := read(q); len(empty.DataList) != 0 || empty.RecordCount != 0 {
		t.Fatal("member rows from a different game")
	}
	q.GameIDs, q.ParentID, q.ChildType = []int{2001}, nested, ChildTypeMemberBet
	detail, err := svc.BetDetail(ctx, viewer, q)
	if err != nil || detail.RecordCount != 1 || detail.DataList[0].MemberId != nested ||
		!decimal.Decimal(detail.DataList[0].BetMoney).Equal(decimal.NewFromInt(30)) {
		t.Fatalf("nested member detail missing or incorrect: %v", err)
	}
	if len(detail.PathInfo.NodeList) != 4 {
		t.Fatalf("incorrect path length: %d", len(detail.PathInfo.NodeList))
	}
	for i, id := range []int64{tr.lv1, tr.agentB, sub, nested} {
		if detail.PathInfo.NodeList[i].NodeId != id {
			t.Fatalf("incorrect path at %d", i)
		}
	}
	q.ParentID, q.ChildType, q.ChildLevel = tr.agentB, 0, 0
	q.PageSize = 10
	mixed := read(q)
	check("mixed direct subtotal", mixed.DataList[1], tr.agentB, ChildTypeMemberAgg, 3, 70)
	q.ChildType, q.ChildLevel = ChildTypeMemberAgg, mixed.ChildLevel
	direct := read(q)
	if direct.RecordCount != 1 {
		t.Fatalf("direct subtotal expanded to %d members", direct.RecordCount)
	}
	check("direct", direct.DataList[0], tr.memberB, ChildTypeMember, 3, 70)
}

func TestParseRangeUsesShanghaiReportDay(t *testing.T) {
	oldLocal := time.Local
	time.Local = time.UTC
	defer func() { time.Local = oldLocal }()
	from, to, err := parseRange("2026-12-9", "2026-12-9")
	if err != nil {
		t.Fatal(err)
	}
	_, offset := from.Zone()
	// 业务日口径：04:00 起点（真实站 03:08/03:25 注单归前一业务日）
	if offset != 8*60*60 || from.Hour() != 4 || !to.Equal(from.AddDate(0, 0, 1)) {
		t.Fatalf("report date range should use business day (04:00) boundaries: from=%s to=%s", from, to)
	}
}

func TestMemberSummaryDayGroupingAndPeriodFilterIntegration(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()
	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}

	now := time.Now()
	noon := time.Date(now.Year(), now.Month(), now.Day(), 12, 0, 0, 0, now.Location())
	day := noon.Format("2006-01-02")
	basePeriod, err := strconv.ParseInt(noon.Format("20060102")+"0685", 10, 64)
	if err != nil {
		t.Fatal(err)
	}
	periods := []int64{basePeriod, basePeriod + 1, basePeriod + 2}
	nextBoundary := time.Date(now.Year(), now.Month(), now.Day()+1, 4, 0, 0, 0, reportLocation)
	timestamps := []time.Time{noon, noon.Add(time.Minute), nextBoundary.Add(-time.Second), nextBoundary}
	for i, ts := range timestamps {
		if err := tx.Exec(`INSERT INTO bets (member_id,game_id,period_no,bet_no,market_type_id,odds,
			bet_money,total_money,water_rate,settle_status,result_status,result_money,water_money,profit_money,created_at)
			VALUES (?,2001,?,201302,21002,1.9,2,2,0,1,'输',0,0,0,?)`,
			tr.memberB, strconv.FormatInt(basePeriod+int64(i), 10), ts).Error; err != nil {
			t.Fatal(err)
		}
	}

	parsed, _, err := parseRange("2026-12-9", "2026-12-9")
	if err != nil || parsed.Day() != 9 || displayReportDay("2026-12-09") != "2026-12-9" {
		t.Fatalf("platform reportday round-trip date rejected: %v", err)
	}

	memberQuery := Query{StartDate: day, EndDate: day, SettleStatus: 1, GameIDs: []int{2001}, ParentID: tr.memberB, ChildType: ChildTypeMember}
	daily, err := svc.MemberSummary(ctx, viewer, memberQuery)
	if err != nil {
		t.Fatal(err)
	}
	if daily.RecordCount != 1 || len(daily.DataList) != 3 {
		t.Fatalf("same-day periods should produce one date row plus footers: records=%d rows=%d", daily.RecordCount, len(daily.DataList))
	}
	row := daily.DataList[0]
	if row.PeriodNo != periods[0] || row.BetCount != 3 || !decimal.Decimal(row.BetMoney).Equal(decimal.NewFromInt(6)) {
		t.Fatalf("date row should aggregate all three periods from the first period: %+v", row)
	}
	roundtripQuery := memberQuery
	roundtripQuery.StartDate, roundtripQuery.EndDate = row.ReportDay, row.ReportDay
	roundtrip, err := svc.MemberSummary(ctx, viewer, roundtripQuery)
	if err != nil || roundtrip.RecordCount != 1 {
		t.Fatalf("returned reportday cannot drill back into the same date: %v", err)
	}

	memberQuery.PeriodNo = periods[0]
	filtered, err := svc.MemberSummary(ctx, viewer, memberQuery)
	if err != nil {
		t.Fatal(err)
	}
	if filtered.RecordCount != 1 || filtered.DataList[0].BetCount != 1 ||
		!decimal.Decimal(filtered.DataList[0].BetMoney).Equal(decimal.NewFromInt(2)) {
		t.Fatalf("member summary ignored period filter: %+v", filtered.DataList)
	}

	detailQuery := memberQuery
	detailQuery.ChildType = ChildTypeMemberBet
	detail, err := svc.BetDetail(ctx, viewer, detailQuery)
	if err != nil {
		t.Fatal(err)
	}
	if detail.RecordCount != 1 || detail.DataList[0].PeriodNo != strconv.FormatInt(periods[0], 10) {
		t.Fatalf("bet detail ignored period filter: count=%d rows=%+v", detail.RecordCount, detail.DataList)
	}
	detailQuery.PeriodNo = 0
	allDetail, err := svc.BetDetail(ctx, viewer, detailQuery)
	if err != nil {
		t.Fatal(err)
	}
	if allDetail.RecordCount != 3 {
		t.Fatalf("all-period detail count = %d, want 3", allDetail.RecordCount)
	}

	rootQuery := Query{StartDate: day, EndDate: day, SettleStatus: 1, GameIDs: []int{2001}, PeriodNo: periods[0]}
	root, err := svc.Summary(ctx, viewer, rootQuery)
	if err != nil {
		t.Fatal(err)
	}
	var branch SummaryRow
	for _, item := range root.DataList {
		if item.ChildId == tr.agentB {
			branch = item
		}
	}
	if branch.BetCount != 1 || !decimal.Decimal(branch.BetMoney).Equal(decimal.NewFromInt(2)) {
		t.Fatalf("root summary ignored period filter: %+v", root.DataList)
	}
}

func TestReportSummaryIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	now := time.Now()
	// B 线：2 注（4 元），会员净输 1.8；C 线：1 注（10 元），会员赢 3
	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(-2),
		decimal.RequireFromString("2"), false, now)
	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.RequireFromString("0.2"),
		decimal.RequireFromString("2"), true, now)
	placeBet(t, tx, tr.memberC, tr.agentC, 3, tr.lv1, decimal.NewFromInt(10), decimal.NewFromInt(3),
		decimal.RequireFromString("2"), true, now)

	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	start, end := todayRange()
	q := Query{StartDate: start, EndDate: end, SettleStatus: 1, PageIndex: 1, PageSize: 100}
	data, err := svc.Summary(ctx, viewer, q)
	if err != nil {
		t.Fatalf("Summary: %v", err)
	}
	// 两行数据 + 小计 + 总计
	if len(data.DataList) != 4 {
		t.Fatalf("DataList len = %d, want 4（两行 + 小计 + 总计）", len(data.DataList))
	}
	if data.ParentLevel != 2 || data.ChildLevel != 3 {
		t.Errorf("ParentLevel/ChildLevel = %d/%d, want 2/3", data.ParentLevel, data.ChildLevel)
	}
	rowB, rowC := data.DataList[0], data.DataList[1]
	if rowB.ChildId != tr.agentB || rowC.ChildId != tr.agentC {
		t.Fatalf("行顺序错误: %d %d", rowB.ChildId, rowC.ChildId)
	}
	if rowB.ChildType != ChildTypeLine || rowB.ChildLevel != 3 {
		t.Errorf("B 行类型 %d 层级 %d", rowB.ChildType, rowB.ChildLevel)
	}
	if !decimal.Decimal(rowB.MemberResultMoney).Equal(decimal.RequireFromString("-1.8")) ||
		!decimal.Decimal(rowB.MemberWaterMoney).Equal(decimal.RequireFromString("0.08")) ||
		!decimal.Decimal(rowB.MemberProfitMoney).Equal(decimal.RequireFromString("-1.72")) {
		t.Errorf("B 行会员净输赢/退水口径错误: %+v", rowB)
	}

	// 与黄金验证过的纯函数聚合逐列比对
	wantB := expectedRow(t, tx, tr.lv1, 2, 3, []int64{tr.memberB})
	wantC := expectedRow(t, tx, tr.lv1, 2, 3, []int64{tr.memberC})
	compareRow(t, "B", rowB, wantB)
	compareRow(t, "C", rowC, wantC)

	// 兄弟行占比：B 占成上缴 4×U_B，C 占成上缴 10×U_C
	holdB := decimal.Decimal(rowB.ChildHoldMoneyTurnOver)
	holdC := decimal.Decimal(rowC.ChildHoldMoneyTurnOver)
	sum := holdB.Add(holdC)
	if decimal.Decimal(rowB.ChildHoldMoneyTurnOverRate).Sub(holdB.Div(sum)).Abs().GreaterThan(decimal.RequireFromString("0.000001")) {
		t.Errorf("B 上缴占比 = %s, want %s", decimal.Decimal(rowB.ChildHoldMoneyTurnOverRate), holdB.Div(sum))
	}
	if !decimal.Decimal(rowB.TotalResult).Equal(decimal.Decimal(rowB.ParentProfitMoney)) {
		t.Errorf("TotalResult 应等于 ParentProfitMoney")
	}
	// 小计行 = 两行之和，总计行 TotalResult=0
	sub := data.DataList[2]
	if !decimal.Decimal(sub.BetMoney).Equal(decimal.NewFromInt(14)) {
		t.Errorf("小计下注 = %s, want 14", decimal.Decimal(sub.BetMoney))
	}
	if sub.BetCount != 3 {
		t.Errorf("小计注数 = %d, want 3", sub.BetCount)
	}
	if !decimal.Decimal(data.DataList[3].TotalResult).IsZero() {
		t.Errorf("总计行 TotalResult 应为 0")
	}

	// childtype=1：整线聚合成一行
	qPseudo := q
	qPseudo.ParentID = tr.agentB
	qPseudo.ChildType = ChildTypeLine
	pseudo, err := svc.Summary(ctx, viewer, qPseudo)
	if err != nil {
		t.Fatalf("pseudo Summary: %v", err)
	}
	pr := pseudo.DataList[0]
	if pr.ChildType != ChildTypeMemberAgg || pr.ChildLevel != LevelMember {
		t.Errorf("汇总行类型 %d 层级 %d, want %d/%d", pr.ChildType, pr.ChildLevel, ChildTypeMemberAgg, LevelMember)
	}
	if !decimal.Decimal(pr.BetMoney).Equal(decimal.NewFromInt(4)) {
		t.Errorf("汇总行下注 = %s, want 4", decimal.Decimal(pr.BetMoney))
	}

	// 权限：B 不能看 A 的报表
	viewerB, _ := svc.Account(ctx, tr.agentB)
	qForbidden := q
	qForbidden.ParentID = tr.lv1
	if _, err := svc.Summary(ctx, viewerB, qForbidden); !errors.Is(err, ErrForbidden) {
		t.Errorf("B 看 A 报表应被拒绝，得到 %v", err)
	}

	// 天数上限：中间层 30 天
	qLong := q
	qLong.StartDate = time.Now().AddDate(0, 0, -40).Format("2006-01-02")
	if _, err := svc.Summary(ctx, viewerB, qLong); err == nil {
		t.Errorf("40 天查询应超上限被拒")
	}

	// 日期范围过滤：40 天前的注单不进今日报表
	old := now.AddDate(0, 0, -40)
	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(-2),
		decimal.RequireFromString("2"), false, old)
	again, err := svc.Summary(ctx, viewer, q)
	if err != nil {
		t.Fatal(err)
	}
	if again.DataList[0].BetCount != 2 {
		t.Errorf("日期过滤后 B 注数 = %d, want 2", again.DataList[0].BetCount)
	}
}

// expectedRow 用 bet.AggregateReportRow（黄金数据验证过）算期望值。
func expectedRow(t *testing.T, tx *gorm.DB, parentID int64, parentLevel, childLevel int, memberIDs []int64) bet.ReportRow {
	t.Helper()
	var inputs []bet.ReportBetInput
	for _, mid := range memberIDs {
		var bets []struct {
			ID          int64           `gorm:"column:id"`
			TotalMoney  decimal.Decimal `gorm:"column:total_money"`
			ProfitMoney decimal.Decimal `gorm:"column:profit_money"`
			WaterMoney  decimal.Decimal `gorm:"column:water_money"`
		}
		if err := tx.Raw(`SELECT id, total_money, profit_money, water_money FROM bets WHERE member_id = ? AND settle_status = 1`, mid).
			Scan(&bets).Error; err != nil {
			t.Fatal(err)
		}
		for _, b := range bets {
			var shares []bet.BetShare
			if err := tx.Raw(`SELECT bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds
				FROM bet_shares WHERE bet_id = ?`, b.ID).Scan(&shares).Error; err != nil {
				t.Fatal(err)
			}
			var results []bet.BetShareResult
			if err := tx.Raw(`SELECT bet_id, level, result_money, water_money, commission_diff, odds_diff, profit,
				total_profit, hold_turnover, profit_turnover FROM bet_share_results WHERE bet_id = ?`, b.ID).
				Scan(&results).Error; err != nil {
				t.Fatal(err)
			}
			inputs = append(inputs, bet.ReportBetInput{
				Stake: b.TotalMoney, MemberResult: b.ProfitMoney, MemberWater: b.WaterMoney,
				Shares: shares, Results: results,
			})
		}
	}
	row, err := bet.AggregateReportRow(parentLevel, childLevel, inputs)
	if err != nil {
		t.Fatalf("AggregateReportRow: %v", err)
	}
	return row
}

func compareRow(t *testing.T, name string, got SummaryRow, want bet.ReportRow) {
	t.Helper()
	tol := decimal.RequireFromString("0.000001")
	pairs := []struct {
		col      string
		got, exp decimal.Decimal
	}{
		{"BetMoney", decimal.Decimal(got.BetMoney), want.BetMoney},
		{"MemberResultMoney", decimal.Decimal(got.MemberResultMoney), want.MemberResultMoney},
		{"MemberWaterMoney", decimal.Decimal(got.MemberWaterMoney), want.MemberWaterMoney},
		{"MemberProfitMoney", decimal.Decimal(got.MemberProfitMoney), want.MemberProfitMoney},
		{"ChildHoldMoneyTurnOver", decimal.Decimal(got.ChildHoldMoneyTurnOver), want.ChildHoldMoneyTurnOver},
		{"ChildProfitMoneyTurnOver", decimal.Decimal(got.ChildProfitMoneyTurnOver), want.ChildProfitMoneyTurnOver},
		{"ParentHoldMoney", decimal.Decimal(got.ParentHoldMoney), want.ParentHoldMoney},
		{"ParentProfitMoney", decimal.Decimal(got.ParentProfitMoney), want.ParentProfitMoney},
		{"ParentHoldMoneyTurnOver", decimal.Decimal(got.ParentHoldMoneyTurnOver), want.ParentHoldMoneyTurnOver},
		{"ParentProfitMoneyTurnOver", decimal.Decimal(got.ParentProfitMoneyTurnOver), want.ParentProfitMoneyTurnOver},
		{"ParentDiffWaterMoney", decimal.Decimal(got.ParentDiffWaterMoney), want.ParentDiffWaterMoney},
	}
	for _, p := range pairs {
		if p.got.Sub(p.exp).Abs().GreaterThan(tol) {
			t.Errorf("%s %s got %s want %s", name, p.col, p.got, p.exp)
		}
	}
}

func TestReportBetDetailIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	now := time.Now()
	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2), decimal.NewFromInt(-2),
		decimal.RequireFromString("2"), false, now)

	viewer, _ := svc.Account(ctx, tr.lv1)
	start, end := todayRange()
	data, err := svc.BetDetail(ctx, viewer, Query{StartDate: start, EndDate: end, SettleStatus: 1, ParentID: tr.memberB})
	if err != nil {
		t.Fatalf("BetDetail: %v", err)
	}
	if data.RecordCount != 1 || len(data.DataList) != 3 {
		t.Fatalf("明细 RecordCount=%d, 行数=%d，预期一注及小计和总计", data.RecordCount, len(data.DataList))
	}
	for _, footer := range data.DataList[1:] {
		if footer.BetId != 0 || !decimal.Decimal(footer.BetMoney).Equal(decimal.NewFromInt(2)) ||
			!decimal.Decimal(footer.MemberWaterMoney).Equal(decimal.RequireFromString("0.04")) {
			t.Fatalf("明细合计错误: %+v", footer)
		}
	}
	// 真实代理报表契约：本页小计汇总 MemberResultMoneyPossible，最后一行总计该字段恒为 0。
	if !decimal.Decimal(data.DataList[1].MemberResultMoneyPossible).Equal(decimal.RequireFromString("1.8")) ||
		!decimal.Decimal(data.DataList[2].MemberResultMoneyPossible).IsZero() {
		t.Fatalf("明细 possible 页脚错误: subtotal=%s total=%s",
			decimal.Decimal(data.DataList[1].MemberResultMoneyPossible), decimal.Decimal(data.DataList[2].MemberResultMoneyPossible))
	}
	row := data.DataList[0]
	if row.MemberId != tr.memberB || row.GameId != 2001 || row.GameName == "" {
		t.Errorf("明细基础字段错误: %+v", row)
	}
	if !decimal.Decimal(row.MemberResultMoney).Equal(decimal.NewFromInt(-2)) ||
		!decimal.Decimal(row.MemberProfitMoney).Equal(decimal.RequireFromString("-1.96")) ||
		!decimal.Decimal(row.MemberResultMoneyPossible).Equal(decimal.RequireFromString("1.8")) {
		t.Errorf("会员明细金额口径错误: result=%s profit=%s possible=%s",
			decimal.Decimal(row.MemberResultMoney), decimal.Decimal(row.MemberProfitMoney), decimal.Decimal(row.MemberResultMoneyPossible))
	}
	if len(row.Parents) != 9 {
		t.Fatalf("Parents 长度 = %d, want 9（10→2）", len(row.Parents))
	}
	// lv2 行应有查看者自身占成
	if row.Parents[8].Level != 2 || row.Parents[8].Id != tr.lv1 || row.Parents[8].HoldRate == nil {
		t.Errorf("lv2 占成行错误: %+v", row.Parents[8])
	}
	// 查看者自身结果：输注 2 元 × 20% = +0.4
	if !decimal.Decimal(row.YourResultResultMoney).Equal(decimal.RequireFromString("0.4")) {
		t.Errorf("YourResultResultMoney = %s, want 0.4", decimal.Decimal(row.YourResultResultMoney))
	}
	if row.ResultStatus != "输" || row.SettleStatus != 1 {
		t.Errorf("状态字段错误: %s/%d", row.ResultStatus, row.SettleStatus)
	}

	// 会员汇总：按期号聚合
	sum, err := svc.MemberSummary(ctx, viewer, Query{StartDate: start, EndDate: end, SettleStatus: 1, ParentID: tr.memberB})
	if err != nil {
		t.Fatalf("MemberSummary: %v", err)
	}
	if sum.RecordCount != 1 || len(sum.DataList) != 3 || sum.DataList[0].BetCount != 1 {
		t.Fatalf("会员汇总 = %+v", sum.DataList)
	}
	if sum.DataList[0].ChildType != ChildTypeMemberBet {
		t.Errorf("会员汇总 ChildType = %d, want %d", sum.DataList[0].ChildType, ChildTypeMemberBet)
	}
	if !decimal.Decimal(sum.DataList[0].MemberResultMoney).Equal(decimal.NewFromInt(-2)) ||
		!decimal.Decimal(sum.DataList[0].MemberProfitMoney).Equal(decimal.RequireFromString("-1.96")) {
		t.Errorf("会员汇总金额口径错误: %+v", sum.DataList[0])
	}
	for i, label := range []string{"小计", "总计"} {
		footer := sum.DataList[i+1]
		if footer.ReportDay != label || footer.ChildType != 0 || footer.BetCount != 1 ||
			!decimal.Decimal(footer.MemberProfitMoney).Equal(decimal.RequireFromString("-1.96")) {
			t.Fatalf("日报合计错误: %+v", footer)
		}
	}
}

func TestSettledBetReportLedgerReconciliationIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	ctx := context.Background()

	fixedNow := time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC)
	if err := tx.Exec(`UPDATE accounts SET balance = 100 WHERE member_id = ?`, tr.memberB).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`UPDATE accounts SET total_hold_rate = 90 WHERE member_id = ?`, tr.lv1).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`UPDATE accounts SET total_hold_rate = 50 WHERE member_id = ?`, tr.agentB).Error; err != nil {
		t.Fatal(err)
	}
	effective := time.Date(2020, 1, 1, 0, 0, 0, 0, time.UTC)
	for _, row := range [][3]any{
		{tr.memberB, 2001, "50"},
		{tr.agentB, 2001, "20"},
	} {
		if err := tx.Exec(`INSERT INTO account_parent_hold (child_member_id,game_id,parent_hold_rate,effective_from)
			VALUES (?,?,?,?)`, row[0], row[1], row[2], effective).Error; err != nil {
			t.Fatal(err)
		}
	}
	for _, row := range [][2]any{
		{tr.memberB, "3"},
		{tr.agentB, "3.865"},
		{tr.lv1, "3.865"},
	} {
		if err := tx.Exec(`INSERT INTO account_water (member_id,game_id,setting_market_id,handicap_id,water_rate)
			VALUES (?,2001,21002,1,?)`, row[0], row[1]).Error; err != nil {
			t.Fatal(err)
		}
	}

	periodNo := "20200101001"
	drawTS, err := draw.PeriodDrawUnix(2001, periodNo)
	if err != nil {
		t.Fatal(err)
	}
	provider := &reportDrawProvider{
		period: &draw.Period{GameID: 2001, PeriodNo: periodNo},
		result: &draw.Result{GameID: 2001, PeriodNo: periodNo, Numbers: []int{6, 1, 2, 3, 4, 5, 7, 8, 9, 10}, DrawTime: time.Unix(drawTS, 0)},
	}
	odds, err := bet.LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	betSvc := bet.NewService(tx, odds, provider)
	betSvc.SetClock(func() time.Time { return fixedNow })
	outcome, err := betSvc.Place(ctx, tr.memberB, bet.PlaceRequest{
		GameID: 2001, PeriodNo: periodNo,
		BetItems: []bet.PlaceItem{
			{BetNo: 201201, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("2")},
			{BetNo: 201202, Odds: decimal.RequireFromString("1.9827"), BetMoney: decimal.RequireFromString("3")},
		},
	})
	if err != nil || outcome == nil || outcome.Data == nil || len(outcome.Data.BetItems) != 2 {
		t.Fatalf("place outcome=%+v err=%v", outcome, err)
	}
	for _, item := range outcome.Data.BetItems {
		if item.Status != 1 {
			t.Fatalf("bet rejected: %+v", item)
		}
	}
	settlement := bet.NewSettlementService(tx, provider, nil)
	settled, err := settlement.SettleDue(ctx)
	if err != nil || settled != 2 {
		t.Fatalf("settle count=%d err=%v, want 2", settled, err)
	}

	var betRows []bet.Bet
	if err := tx.Where("member_id = ?", tr.memberB).Order("bet_no").Find(&betRows).Error; err != nil || len(betRows) != 2 {
		t.Fatalf("settled bets len=%d err=%v", len(betRows), err)
	}
	expectedMoney := map[int][4]string{
		201201: {"3.9654", "1.9654", "0.06", "2.0254"},
		201202: {"0", "-3", "0.09", "-2.91"},
	}
	for _, row := range betRows {
		exp := expectedMoney[row.BetNo]
		if !row.ResultMoney.Equal(decimal.RequireFromString(exp[0])) ||
			!row.ProfitMoney.Equal(decimal.RequireFromString(exp[1])) ||
			!row.WaterMoney.Equal(decimal.RequireFromString(exp[2])) ||
			!row.NetProfitMoney.Equal(decimal.RequireFromString(exp[3])) {
			t.Fatalf("settled bet %d money mismatch: %+v", row.BetNo, row)
		}
	}

	var balance, ledgerNet decimal.Decimal
	if err := tx.Raw(`SELECT balance FROM accounts WHERE member_id = ?`, tr.memberB).Scan(&balance).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Raw(`SELECT COALESCE(SUM(amount), 0) FROM balance_logs WHERE member_id = ?`, tr.memberB).Scan(&ledgerNet).Error; err != nil {
		t.Fatal(err)
	}
	if !ledgerNet.Equal(decimal.RequireFromString("-0.8846")) ||
		!balance.Equal(decimal.RequireFromString("99.1154")) ||
		!balance.Sub(decimal.RequireFromString("100")).Equal(ledgerNet) {
		t.Fatalf("ledger/account mismatch: opening=100 ledger=%s closing=%s", ledgerNet, balance)
	}

	svc := NewService(tx)
	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	day := fixedNow.Format("2006-01-02")
	q := Query{StartDate: day, EndDate: day, SettleStatus: 1, PageIndex: 1, PageSize: 100}
	summary, err := svc.Summary(ctx, viewer, q)
	if err != nil {
		t.Fatalf("Summary: %v", err)
	}
	var branch SummaryRow
	found := false
	for _, item := range summary.DataList {
		if item.ChildId == tr.agentB {
			branch, found = item, true
		}
	}
	if !found {
		t.Fatalf("agent branch missing from summary: %+v", summary.DataList)
	}
	if branch.BetCount != 2 || !decimal.Decimal(branch.BetMoney).Equal(decimal.NewFromInt(5)) ||
		!decimal.Decimal(branch.MemberResultMoney).Equal(decimal.RequireFromString("-1.0346")) ||
		!decimal.Decimal(branch.MemberWaterMoney).Equal(decimal.RequireFromString("0.15")) ||
		!decimal.Decimal(branch.MemberProfitMoney).Equal(decimal.RequireFromString("-0.8846")) {
		t.Fatalf("summary member amounts mismatch: %+v", branch)
	}
	compareRow(t, "settled-branch", branch, expectedRow(t, tx, tr.lv1, 2, 3, []int64{tr.memberB}))

	memberSummary, err := svc.MemberSummary(ctx, viewer, Query{StartDate: day, EndDate: day, SettleStatus: 1, ParentID: tr.memberB})
	if err != nil {
		t.Fatalf("MemberSummary: %v", err)
	}
	if memberSummary.RecordCount != 1 || len(memberSummary.DataList) != 3 || memberSummary.DataList[0].BetCount != 2 {
		t.Fatalf("member summary shape mismatch: %+v", memberSummary.DataList)
	}
	memberRow := memberSummary.DataList[0]
	if !decimal.Decimal(memberRow.BetMoney).Equal(decimal.NewFromInt(5)) ||
		!decimal.Decimal(memberRow.MemberResultMoney).Equal(decimal.RequireFromString("-1.0346")) ||
		!decimal.Decimal(memberRow.MemberWaterMoney).Equal(decimal.RequireFromString("0.15")) ||
		!decimal.Decimal(memberRow.MemberProfitMoney).Equal(decimal.RequireFromString("-0.8846")) {
		t.Fatalf("member summary amounts mismatch: %+v", memberRow)
	}

	detail, err := svc.BetDetail(ctx, viewer, Query{StartDate: day, EndDate: day, SettleStatus: 1, ParentID: tr.memberB, PageSize: 100})
	if err != nil {
		t.Fatalf("BetDetail: %v", err)
	}
	if detail.RecordCount != 2 || len(detail.DataList) != 4 {
		t.Fatalf("bet detail shape mismatch: %+v", detail.DataList)
	}
	type detailExpect struct {
		memberResult, memberProfit, possible, viewerResult, viewerWater string
	}
	detailExpected := map[int]detailExpect{
		201201: {"1.9654", "2.0254", "1.9654", "-0.78616", "-0.03092"},
		201202: {"-3", "-2.91", "2.9481", "1.2", "-0.04638"},
	}
	seen := map[int]bool{}
	tolerance := decimal.RequireFromString("0.000001")
	for _, row := range detail.DataList {
		exp, ok := detailExpected[row.BetNo]
		if !ok {
			continue
		}
		seen[row.BetNo] = true
		pairs := []struct {
			name string
			got  decimal.Decimal
			want string
		}{
			{"member result", decimal.Decimal(row.MemberResultMoney), exp.memberResult},
			{"member profit", decimal.Decimal(row.MemberProfitMoney), exp.memberProfit},
			{"possible", decimal.Decimal(row.MemberResultMoneyPossible), exp.possible},
			{"viewer result", decimal.Decimal(row.YourResultResultMoney), exp.viewerResult},
			{"viewer water", decimal.Decimal(row.YourResultWaterMoney), exp.viewerWater},
		}
		for _, pair := range pairs {
			if pair.got.Sub(decimal.RequireFromString(pair.want)).Abs().GreaterThan(tolerance) {
				t.Fatalf("bet %d %s=%s want %s", row.BetNo, pair.name, pair.got, pair.want)
			}
		}
	}
	if len(seen) != 2 {
		t.Fatalf("detail rows missing: %+v", detail.DataList)
	}
}

func TestReportUnsettledBetDetailProjectsWaterAndPossibleIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	stake := decimal.NewFromInt(2)
	memberWater := decimal.RequireFromString("0.865")
	chain := []bet.ShareNode{
		{MemberID: tr.memberB, Level: bet.LevelMember, WaterRate: memberWater, Odds: decimal.RequireFromString("1.9")},
		{MemberID: tr.agentB, Level: 3, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50), WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: tr.lv1, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20), WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatal(err)
	}
	var betID int64
	if err := tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds, bet_money,
		total_money, water_rate, settle_status, result_status, result_money, water_money, profit_money, net_profit_money, created_at)
		VALUES (?, 2001, '20261210002', 201302, 21002, 1.9, ?, ?, ?, 0, '未结算', 0, 0, 0, 0, ?)
		RETURNING id`, tr.memberB, stake, stake, memberWater, time.Now()).Scan(&betID).Error; err != nil {
		t.Fatal(err)
	}
	for _, share := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`, betID, share.Level, share.MemberID, share.HoldRate, share.UpperHoldSum, share.WaterRate, share.Odds).Error; err != nil {
			t.Fatal(err)
		}
	}

	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	start, end := todayRange()
	detail, err := svc.BetDetail(ctx, viewer, Query{StartDate: start, EndDate: end, SettleStatus: 0, ParentID: tr.memberB})
	if err != nil || detail.RecordCount != 1 || len(detail.DataList) != 3 {
		t.Fatalf("unsettled detail shape=%+v err=%v", detail, err)
	}
	row := detail.DataList[0]
	// 2026-12-14 真实代理报表（capture-evidence/real-unsettled-possible-20261214-140823）：
	// 未结算行 possible=S×(odds−1)，会员退水按应退金额投影，MemberProfitMoney 仍为 0。
	if !decimal.Decimal(row.MemberResultMoney).IsZero() ||
		!decimal.Decimal(row.MemberProfitMoney).IsZero() ||
		!decimal.Decimal(row.MemberWaterMoney).Equal(decimal.RequireFromString("0.0173")) ||
		!decimal.Decimal(row.MemberResultMoneyPossible).Equal(decimal.RequireFromString("1.8")) ||
		row.ResultStatus != "未结算" {
		t.Fatalf("unsettled member projection mismatch: %+v", row)
	}
	if !decimal.Decimal(row.YourResultResultMoney).IsZero() ||
		!decimal.Decimal(row.YourResultWaterMoney).Equal(decimal.RequireFromString("-0.01546")) {
		t.Fatalf("unsettled viewer projection mismatch: %+v", row)
	}
	if !decimal.Decimal(detail.DataList[1].MemberResultMoneyPossible).Equal(decimal.RequireFromString("1.8")) ||
		!decimal.Decimal(detail.DataList[2].MemberResultMoneyPossible).IsZero() {
		t.Fatalf("unsettled footer possible mismatch: %+v", detail.DataList[1:])
	}
}

func TestAgentReportDetailGameTabIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()
	today := time.Now()
	now := time.Date(today.Year(), today.Month(), today.Day(), 12, 0, 0, 0, today.Location())
	day := now.Format("2006-01-02")
	for _, game := range []int{2001, 2300, 2102} {
		id := placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, decimal.NewFromInt(2),
			decimal.NewFromInt(-2), decimal.NewFromInt(2), false, now)
		if err := tx.Exec("UPDATE bets SET game_id = ? WHERE id = ?", game, id).Error; err != nil {
			t.Fatal(err)
		}
	}
	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		tab   int
		games []int
	}{
		{0, []int{2001, 2300}},
		{2300, []int{2300}},
		{2102, nil},
	} {
		t.Run(fmt.Sprint(tc.tab), func(t *testing.T) {
			c, _ := gin.CreateTestContext(httptest.NewRecorder())
			c.Request = httptest.NewRequest("GET", fmt.Sprintf(
				"/Report/GetReportBetDetail?parentid=%d&startDate=%s&endDate=%s&gameIds=2001,2300&gameId=%d",
				tr.memberB, day, day, tc.tab), nil)
			data, err := svc.BetDetail(ctx, viewer, parseQuery(c))
			if err != nil {
				t.Fatal(err)
			}
			pages := min(len(tc.games), 1)
			if data.CurrentGameId != tc.tab || data.RecordCount != len(tc.games) || data.PageCount != pages {
				t.Errorf("active/count/pages = %d/%d/%d, want %d/%d/%d",
					data.CurrentGameId, data.RecordCount, data.PageCount, tc.tab, len(tc.games), pages)
			}
			want := map[int]bool{}
			for _, game := range tc.games {
				want[game] = true
			}
			for _, row := range data.DataList {
				if row.BetId == 0 {
					continue
				}
				if !want[row.GameId] {
					t.Errorf("unexpected bet for game %d", row.GameId)
				}
				delete(want, row.GameId)
			}
			if len(want) != 0 {
				t.Errorf("missing bets for games %v", want)
			}
			if tc.tab == 0 {
				q := parseQuery(c)
				q.PageIndex, q.PageSize = 2, 1
				page, err := svc.BetDetail(ctx, viewer, q)
				if err != nil {
					t.Fatal(err)
				}
				if page.RecordCount != 2 || page.PageCount != 2 || len(page.DataList) != 3 ||
					page.DataList[0].GameId != 2001 || page.DataList[1].BetId != 0 || page.DataList[2].BetId != 0 ||
					!decimal.Decimal(page.DataList[1].BetMoney).Equal(decimal.NewFromInt(2)) ||
					!decimal.Decimal(page.DataList[2].BetMoney).Equal(decimal.NewFromInt(4)) {
					t.Fatalf("page 2 should contain one bet, its subtotal, and a total for both bets: %+v", page)
				}
			}
			var tabs []int
			for _, tab := range data.GameList {
				tabs = append(tabs, tab.GameId)
			}
			if fmt.Sprint(tabs) != "[0 2001 2300]" {
				t.Errorf("tabs = %v, want [0 2001 2300]", tabs)
			}
		})
	}
}

func TestReportInitAndPeriodsIntegration(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	init, err := svc.LimitDays(ctx, CompanyViewer())
	if err != nil {
		t.Fatalf("LimitDays: %v", err)
	}
	if init.LimitDays != 45 {
		t.Errorf("公司 LimitDays = %d, want 45", init.LimitDays)
	}
	if len(init.Games) < 9 {
		t.Errorf("Games 数量 = %d, want ≥9", len(init.Games))
	}
	if len(init.Last3Months) != 3 || init.Last3Months[2] != time.Now().AddDate(0, -1, 0).Format("2006/01") {
		t.Errorf("Last3Months = %v", init.Last3Months)
	}

	agent, err := svc.Account(ctx, 2)
	if err == nil {
		agentInit, err := svc.LimitDays(ctx, agent)
		if err != nil {
			t.Fatalf("agent LimitDays: %v", err)
		}
		if agentInit.LimitDays != 30 {
			t.Errorf("代理 LimitDays = %d, want 30", agentInit.LimitDays)
		}
	}

	if got := svc.CompanyGames(ctx); len(got) < 9 {
		t.Errorf("CompanyGames = %d, want ≥9", len(got))
	}

	period := fmt.Sprintf("T%d", time.Now().UnixNano())
	if err := tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time)
		VALUES (2001, ?, '1,2,3', 1, now())`, period).Error; err != nil {
		t.Fatalf("insert draw: %v", err)
	}
	// 业务日口径：与 parseRange 一致，避免 00:00-04:00 运行时样本落区间外
	today := businessReportDay(time.Now())
	data, err := svc.Periods(ctx, fmt.Sprintf(`{"startDate":%q,"endDate":%q,"gameId":2001}`, today, today), 0)
	if err != nil {
		t.Fatalf("Periods: %v", err)
	}
	periods, _ := data["Periods"].([]string)
	found := false
	for _, p := range periods {
		if p == period {
			found = true
		}
	}
	if !found {
		t.Errorf("期号 %s 未出现在 %v", period, periods)
	}
}

func summaryChild(t *testing.T, data *SummaryData, id int64) SummaryRow {
	t.Helper()
	for _, row := range data.DataList {
		if row.ChildId == id {
			return row
		}
	}
	t.Fatalf("missing summary child %d", id)
	return SummaryRow{}
}

func moneyEqual(got Num, want decimal.Decimal) bool {
	return decimal.Decimal(got).Equal(want)
}

// TestReportSettleStatusZeroExcludesSettled 覆盖总账、我的占成、会员日报和逐注明细：
// settleStatus=0 只含未结，=1 只含已结；全已结时未结查询金额为 0。
func TestReportSettleStatusZeroExcludesSettled(t *testing.T) {
	db := reportDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	tr := setupTree(t, tx)
	svc := NewService(tx)
	ctx := context.Background()

	day := businessReportDay(time.Now())
	parsed, err := time.ParseInLocation("2006-01-02", day, reportLocation)
	if err != nil {
		t.Fatal(err)
	}
	now := parsed.Add(12 * time.Hour)
	water := decimal.RequireFromString("2")
	settledStake := decimal.NewFromInt(2)
	openStake := decimal.NewFromInt(3)
	settledResult := decimal.NewFromInt(-2)
	settledWater := settledStake.Mul(water).Div(decimal.NewFromInt(100))
	settledProfit := settledResult.Add(settledWater)

	placeBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, settledStake, settledResult, water, false, now)
	openID := placeUnsettledBet(t, tx, tr.memberB, tr.agentB, 3, tr.lv1, openStake, water, now)
	placeBet(t, tx, tr.memberC, tr.agentC, 3, tr.lv1, decimal.NewFromInt(10), decimal.NewFromInt(3), water, true, now)

	viewer, err := svc.Account(ctx, tr.lv1)
	if err != nil {
		t.Fatal(err)
	}

	var openHold decimal.Decimal
	if err := tx.Raw(`SELECT hold_rate * ? / 100 FROM bet_shares WHERE bet_id = ? AND level = 2`, openStake, openID).
		Scan(&openHold).Error; err != nil {
		t.Fatal(err)
	}
	if !openHold.GreaterThan(decimal.Zero) {
		t.Fatal("unsettled share hold should be positive")
	}

	checkSplit := func(t *testing.T, reportType int) {
		t.Helper()
		base := Query{StartDate: day, EndDate: day, ReportType: reportType, GameIDs: []int{2001}, PageIndex: 1, PageSize: 100}
		settledQ := base
		settledQ.SettleStatus = 1
		openQ := base
		openQ.SettleStatus = 0

		settled, err := svc.Summary(ctx, viewer, settledQ)
		if err != nil {
			t.Fatalf("settled summary type %d: %v", reportType, err)
		}
		open, err := svc.Summary(ctx, viewer, openQ)
		if err != nil {
			t.Fatalf("unsettled summary type %d: %v", reportType, err)
		}
		rowB := summaryChild(t, settled, tr.agentB)
		rowC := summaryChild(t, settled, tr.agentC)
		if rowB.BetCount != 1 || !moneyEqual(rowB.BetMoney, settledStake) || !moneyEqual(rowB.MemberProfitMoney, settledProfit) {
			t.Errorf("type %d settled B count/money/profit = %d/%s/%s, want 1/%s/%s",
				reportType, rowB.BetCount, decimal.Decimal(rowB.BetMoney), decimal.Decimal(rowB.MemberProfitMoney), settledStake, settledProfit)
		}
		if rowC.BetCount != 1 || !moneyEqual(rowC.BetMoney, decimal.NewFromInt(10)) {
			t.Errorf("type %d settled C = %d/%s, want 1/10", reportType, rowC.BetCount, decimal.Decimal(rowC.BetMoney))
		}
		openB := summaryChild(t, open, tr.agentB)
		openC := summaryChild(t, open, tr.agentC)
		if openB.BetCount != 1 || !moneyEqual(openB.BetMoney, openStake) ||
			!moneyEqual(openB.MemberResultMoney, decimal.Zero) || !moneyEqual(openB.MemberWaterMoney, decimal.Zero) ||
			!moneyEqual(openB.MemberProfitMoney, decimal.Zero) {
			t.Errorf("type %d unsettled B count/money/result/water/profit = %d/%s/%s/%s/%s, want 1/%s/0/0/0",
				reportType, openB.BetCount, decimal.Decimal(openB.BetMoney), decimal.Decimal(openB.MemberResultMoney),
				decimal.Decimal(openB.MemberWaterMoney), decimal.Decimal(openB.MemberProfitMoney), openStake)
		}
		if decimal.Decimal(openB.ParentHoldMoney).Sub(openHold).Abs().GreaterThan(decimal.RequireFromString("0.000001")) {
			t.Errorf("type %d unsettled hold = %s, want %s", reportType, decimal.Decimal(openB.ParentHoldMoney), openHold)
		}
		if openC.BetCount != 0 || !moneyEqual(openC.BetMoney, decimal.Zero) || !moneyEqual(openC.MemberProfitMoney, decimal.Zero) {
			t.Errorf("type %d all-settled line still visible when unsettled: count=%d money=%s profit=%s",
				reportType, openC.BetCount, decimal.Decimal(openC.BetMoney), decimal.Decimal(openC.MemberProfitMoney))
		}

		line := openQ
		line.ParentID = tr.agentB
		line.ChildType = ChildTypeLine
		rolled, err := svc.Summary(ctx, viewer, line)
		if err != nil {
			t.Fatalf("line summary: %v", err)
		}
		if rolled.DataList[0].BetCount != 1 || !moneyEqual(rolled.DataList[0].BetMoney, openStake) ||
			!moneyEqual(rolled.DataList[0].MemberProfitMoney, decimal.Zero) {
			t.Errorf("type %d line rollup = %d/%s/%s, want 1/%s/0",
				reportType, rolled.DataList[0].BetCount, decimal.Decimal(rolled.DataList[0].BetMoney),
				decimal.Decimal(rolled.DataList[0].MemberProfitMoney), openStake)
		}
	}
	checkSplit(t, 0)
	checkSplit(t, 3)

	memberQ := func(status int) Query {
		return Query{StartDate: day, EndDate: day, SettleStatus: status, GameIDs: []int{2001}, ParentID: tr.memberB}
	}
	dailyOpen, err := svc.MemberSummary(ctx, viewer, memberQ(0))
	if err != nil {
		t.Fatal(err)
	}
	dailySettled, err := svc.MemberSummary(ctx, viewer, memberQ(1))
	if err != nil {
		t.Fatal(err)
	}
	detailOpen, err := svc.BetDetail(ctx, viewer, memberQ(0))
	if err != nil {
		t.Fatal(err)
	}
	detailSettled, err := svc.BetDetail(ctx, viewer, memberQ(1))
	if err != nil {
		t.Fatal(err)
	}
	if dailyOpen.RecordCount != 1 || detailOpen.RecordCount != 1 ||
		dailyOpen.DataList[0].BetCount != 1 || detailOpen.DataList[0].SettleStatus != 0 ||
		!moneyEqual(dailyOpen.DataList[0].BetMoney, openStake) || !moneyEqual(detailOpen.DataList[0].BetMoney, openStake) ||
		!moneyEqual(dailyOpen.DataList[0].MemberProfitMoney, decimal.Zero) || !moneyEqual(detailOpen.DataList[0].MemberProfitMoney, decimal.Zero) {
		t.Errorf("unsettled daily/detail = daily %+v detail count %d status %d money %s",
			dailyOpen.DataList, detailOpen.RecordCount, detailOpen.DataList[0].SettleStatus, decimal.Decimal(detailOpen.DataList[0].BetMoney))
	}
	if dailySettled.RecordCount != 1 || detailSettled.RecordCount != 1 ||
		detailSettled.DataList[0].SettleStatus != 1 ||
		!moneyEqual(dailySettled.DataList[0].BetMoney, settledStake) || !moneyEqual(detailSettled.DataList[0].BetMoney, settledStake) ||
		!moneyEqual(dailySettled.DataList[0].MemberProfitMoney, settledProfit) || !moneyEqual(detailSettled.DataList[0].MemberProfitMoney, settledProfit) {
		t.Errorf("settled daily/detail diverged: daily %+v detail %+v", dailySettled.DataList[0], detailSettled.DataList[0])
	}
	emptyQ := Query{StartDate: day, EndDate: day, SettleStatus: 0, GameIDs: []int{2001}, ParentID: tr.memberC}
	emptyDaily, err := svc.MemberSummary(ctx, viewer, emptyQ)
	if err != nil {
		t.Fatal(err)
	}
	emptyDetail, err := svc.BetDetail(ctx, viewer, emptyQ)
	if err != nil {
		t.Fatal(err)
	}
	if emptyDaily.RecordCount != 0 || len(emptyDaily.DataList) != 0 || emptyDetail.RecordCount != 0 || len(emptyDetail.DataList) != 0 {
		t.Errorf("all-settled member unsettled views not empty: daily %d/%d detail %d/%d",
			emptyDaily.RecordCount, len(emptyDaily.DataList), emptyDetail.RecordCount, len(emptyDetail.DataList))
	}
}
