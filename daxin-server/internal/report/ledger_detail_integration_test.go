package report

import (
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"slices"
	"testing"

	"github.com/gin-gonic/gin"
)

type ledgerViewer int64

func (v ledgerViewer) ParseToken(string) (int64, bool) { return int64(v), true }

func TestLedgerItemDetail(t *testing.T) {
	tx := reportDB(t).Begin()
	defer tx.Rollback()
	tree := setupTree(t, tx)
	exec := func(sql string, args ...any) {
		t.Helper()
		if err := tx.Exec(sql, args...).Error; err != nil {
			t.Fatal(err)
		}
	}
	// RIZ-1552 的五笔正控。另加同分类不同项、同项第二页和无映射无快照的历史注。
	exec(`INSERT INTO bet_item_setting_map(game_id,bet_no,bet_market_id,setting_market_id,bet_market_name,item_name)
 VALUES (2001,201101,2011,2011,'冠军','冠军 1'),(2001,201102,2011,2011,'冠军','冠军 2')
 ON CONFLICT(game_id,bet_no) DO UPDATE SET bet_market_id=EXCLUDED.bet_market_id`)
	add := func(id, game, category, item, status, money int, member, agent int64) {
		t.Helper()
		exec(`INSERT INTO bets(id,member_id,game_id,period_no,market_type_id,bet_no,bet_no_name,odds,bet_money,total_money,water_rate,settle_status,created_at)
 VALUES(?,?,?,'20990101001',?,?,'test',1.9,?,?,2,?,'2026-12-17 12:00:00+08')`, id, member, game, category, item, money, money, status)
		if agent == 0 {
			return
		}
		exec(`INSERT INTO bet_shares(bet_id,level,member_id,hold_rate,upper_hold_sum,water_rate,odds)
 VALUES(?,2,?,40,0,3.865,1.9),(?,3,?,50,40,3.865,1.9)`, id, tree.lv1, id, agent)
	}
	m, a := tree.memberB, tree.agentB
	add(1552001, 2001, 9999, 201101, 1, 2, m, a)
	add(1552002, 2001, 2012, 201201, 1, 4, m, a)
	add(1552003, 2001, 2011, 201101, 0, 3, m, a)
	add(1552004, 2001, 2013, 201301, 1, 10, tree.memberC, tree.agentC)
	add(1552005, 2300, 13001, 1300101, 1, 7, m, a)
	const day = "startDate=2026-12-17&endDate=2026-12-17"
	const ledger = "&reportType=1&childtype=12"
	const first = "&gameIds=2001&marketcategoryid=2011&betno=201101"
	const base = day + ledger + first
	parent := func(id int64) string { return fmt.Sprintf("&parentid=%d", id) }
	check := func(name string, viewer int64, query string, code, count, pages int, want ...int64) {
		t.Run(name, func(t *testing.T) {
			r := gin.New()
			NewHandler(NewService(tx), ledgerViewer(viewer), "", "").RegisterRoutes(r)
			req := httptest.NewRequest("GET", "/Report/GetReportBetDetail?"+query, nil)
			req.Header.Set("Authorization", "Bearer test")
			w := httptest.NewRecorder()
			r.ServeHTTP(w, req)
			var resp struct {
				Status int
				Data   struct {
					RecordCount, PageCount int
					DataList               []struct{ BetId int64 }
				}
			}
			if w.Code != code || json.Unmarshal(w.Body.Bytes(), &resp) != nil {
				t.Fatalf("%d %s", w.Code, w.Body.String())
			}
			if code != 200 {
				return
			}
			d := resp.Data
			var ids []int64
			for _, row := range d.DataList {
				if row.BetId != 0 {
					ids = append(ids, row.BetId)
				}
			}
			if resp.Status != 1 || d.DataList == nil || d.RecordCount != count || d.PageCount != pages || !slices.Equal(ids, want) {
				t.Fatalf("HTTP %d count=%d pages=%d ids=%v, want %d %d %v", code, d.RecordCount, d.PageCount, ids, count, pages, want)
			}
		})
	}
	check("default", a, base, 200, 1, 1, 1552001)
	check("second", a, day+ledger+"&gameIds=2001&marketcategoryid=2012&betno=201201", 200, 1, 1, 1552002)
	check("open", a, base+"&settleStatus=0", 200, 1, 1, 1552003)
	sibling := day + ledger + "&gameIds=2001&marketcategoryid=2013&betno=201301"
	check("other line", tree.lv1, sibling, 200, 1, 1, 1552004)
	check("invisible", a, sibling, 200, 0, 0)
	check("forbidden", a, sibling+parent(tree.agentC), 403, 0, 0)
	check("other game", a, day+ledger+"&gameIds=2300&marketcategoryid=13001&betno=1300101", 200, 1, 1, 1552005)
	add(1552006, 2001, 2011, 201102, 1, 6, m, a)
	add(1552007, 2001, 2011, 201101, 1, 8, m, a)
	add(1552008, 2001, 9991, 999101, 1, 9, m, 0)
	check("same category", a, day+ledger+"&gameIds=2001&marketcategoryid=2011&betno=201102", 200, 1, 1, 1552006)
	check("page1", a, base+"&pagesize=1&periodNo=20990101001", 200, 2, 2, 1552007)
	check("page2", a, base+"&pagesize=1&pageindex=2", 200, 2, 2, 1552001)
	check("past end", a, base+"&pagesize=1&pageindex=3", 200, 2, 2)
	check("member1", a, day+parent(m)+"&gameIds=2001&pagesize=3", 200, 5, 2, 1552008, 1552007, 1552006)
	check("member2", a, base+parent(m)+"&pagesize=3&pageindex=2", 200, 5, 2, 1552002, 1552001)
	check("target", tree.lv1, base+parent(a), 200, 2, 1, 1552007, 1552001)
	check("branch", a, base+fmt.Sprintf("&branchid=%d&branchlevel=3", a), 200, 2, 1, 1552007, 1552001)
	legacy := day + ledger + "&gameIds=2001&marketcategoryid=9991&betno=999101"
	check("legacy", a, legacy, 200, 1, 1, 1552008)
	for name, q := range map[string]string{
		"date":            "start=2026-12-18&end=2026-12-18" + ledger + first,
		"period":          base + "&periodNo=20990101002",
		"game":            day + ledger + "&gameIds=2300&marketcategoryid=2011&betno=201101",
		"detail game":     base + "&gameId=2300",
		"category":        day + ledger + "&gameIds=2001&marketcategoryid=9999&betno=201101",
		"item":            day + ledger + "&gameIds=2001&marketcategoryid=2011&betno=201201",
		"line":            base + fmt.Sprintf("&branchid=%d", tree.agentC),
		"legacy excluded": legacy + fmt.Sprintf("&branchid=%d", a),
		"ordinary":        day + first,
		"wrong type":      day + "&reportType=3&childtype=12" + first,
		"wrong child":     day + "&reportType=1&childtype=10" + first,
		"no game":         day + ledger + "&marketcategoryid=2011&betno=201101",
		"no item":         day + ledger + "&gameIds=2001&marketcategoryid=2011",
		"no category":     day + ledger + "&gameIds=2001&betno=201101",
	} {
		check(name, a, q, 200, 0, 0)
	}
	// Navigation to the current child is allowed, but the viewer must also
	// be above that target on each individual placement snapshot.
	exec("UPDATE bet_shares SET member_id=? WHERE bet_id=1552007 AND level=2", tree.agentC)
	check("viewer snapshot", tree.lv1, base+parent(a), 200, 1, 1, 1552001)
	exec("UPDATE bet_shares SET member_id=? WHERE bet_id=1552007 AND level=2", tree.lv1)
	check("legacy mixed", a, legacy+fmt.Sprintf("&branchid=%d&branchlevel=3&includeMissingSnapshot=1", a), 200, 1, 1, 1552008)
	// A new parent must not inherit a placement snapshot. Legacy rows follow the current tree.
	exec("UPDATE accounts SET parent_id=? WHERE member_id=?", tree.agentC, m)
	check("old owner", a, base, 200, 2, 1, 1552007, 1552001)
	check("new owner", tree.agentC, base, 200, 0, 0)
	check("legacy moved", a, legacy, 200, 0, 0)
}
