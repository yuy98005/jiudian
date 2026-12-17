package monitor

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"slices"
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

func monitorDB(t *testing.T) *gorm.DB {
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

func currentPeriodNo(t *testing.T, ctx context.Context, gameID int) string {
	t.Helper()
	period, err := draw.NewLocal().CurrentPeriod(ctx, gameID)
	if err != nil {
		t.Fatalf("CurrentPeriod(%d): %v", gameID, err)
	}
	return period.PeriodNo
}

func requireMarketStatMoney(t *testing.T, rows []MarketStat, marketID int, expected decimal.Decimal) {
	t.Helper()
	for _, row := range rows {
		if row.MarketTypeId == marketID {
			if !decimal.Decimal(row.SumMoney).Equal(expected) {
				t.Errorf("MarketTypeId %d TotalStatData = %s, want %s", marketID, decimal.Decimal(row.SumMoney), expected)
			}
			return
		}
	}
	t.Errorf("MarketTypeId %d TotalStatData 行缺失", marketID)
}

func requireOddsTotalMoney(t *testing.T, rows []OddsItem, betNo int, expected decimal.Decimal) {
	t.Helper()
	for _, row := range rows {
		if row.BetNo == betNo {
			if !decimal.Decimal(row.TotalMoney).Equal(expected) {
				t.Errorf("BetNo %d TotalMoney = %s, want %s", betNo, decimal.Decimal(row.TotalMoney), expected)
			}
			return
		}
	}
	t.Errorf("BetNo %d OddsData 行缺失", betNo)
}

func TestMonitorListIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	seq := 0
	insert := func(level int, parentID int64) int64 {
		var id int64
		seq++
		name := fmt.Sprintf("mn%d_%d_%d", level, suffix, seq)
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error; err != nil {
			t.Fatalf("insert account: %v", err)
		}
		return id
	}
	lv1 := insert(2, 0)
	agent := insert(3, lv1)
	member := insert(11, agent)

	// 落一注（占成 20/50/25/5）
	chain := []bet.ShareNode{
		{MemberID: member, Level: bet.LevelMember, WaterRate: decimal.NewFromInt(2), Odds: decimal.RequireFromString("1.9")},
		{MemberID: agent, Level: 3, LineTotal: decimal.NewFromInt(50), HoldOnChild: decimal.NewFromInt(50),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
		{MemberID: lv1, Level: bet.LevelLv1, LineTotal: decimal.NewFromInt(90), HoldOnChild: decimal.NewFromInt(20),
			WaterRate: decimal.RequireFromString("3.865"), Odds: decimal.RequireFromString("1.9")},
	}
	shares, err := bet.ComputeShares(chain, true, decimal.NewFromInt(95))
	if err != nil {
		t.Fatal(err)
	}
	var betID int64
	if err := tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name, odds,
			bet_money, total_money, water_rate, bet_status, settle_status, created_at)
		VALUES (?, 2001, '20261210999', 201302, 21002, '冠军 双', 1.9, 2, 2, 2, 1, 0, now()) RETURNING id`, member).
		Scan(&betID).Error; err != nil {
		t.Fatalf("insert bet: %v", err)
	}
	for _, s := range shares {
		if err := tx.Exec(`INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
			VALUES (?, ?, ?, ?, ?, ?, ?)`, betID, s.Level, s.MemberID, s.HoldRate, s.UpperHoldSum, s.WaterRate, s.Odds).Error; err != nil {
			t.Fatal(err)
		}
	}

	// 一级视角：能看到整条线的注单
	viewer, err := svc.Account(ctx, lv1)
	if err != nil {
		t.Fatal(err)
	}
	data, err := svc.List(ctx, viewer, Query{GameIDs: []int{2001}, PageIndex: 1, PageSize: 30})
	if err != nil {
		t.Fatalf("List: %v", err)
	}
	if data.Condition.RecordCount != 1 || len(data.BetList) != 1 {
		t.Fatalf("行数 = %d/%d, want 1", data.Condition.RecordCount, len(data.BetList))
	}
	row := data.BetList[0]
	if row.BetId != betID || row.GameName == "" || row.BetNoFullName != "冠军 双" {
		t.Errorf("行基础字段错误: %+v", row)
	}
	// HoldMoney = 一级实占 20% × 2 = 0.4
	if !decimal.Decimal(row.HoldMoney).Equal(decimal.RequireFromString("0.4")) {
		t.Errorf("HoldMoney = %s, want 0.4", decimal.Decimal(row.HoldMoney))
	}
	// 一级查看者的滚单层级是 11..3。会员账号在 11，三级占成 50，中间空层保留。
	wantLevels := []int{11, 10, 9, 8, 7, 6, 5, 4, 3}
	if len(row.Proxies) != len(wantLevels) {
		t.Fatalf("Proxies len = %d, want %d (%+v)", len(row.Proxies), len(wantLevels), row.Proxies)
	}
	agentAcc, err := svc.Account(ctx, agent)
	if err != nil {
		t.Fatal(err)
	}
	for i, level := range wantLevels {
		proxy := row.Proxies[i]
		if proxy.Level != level {
			t.Fatalf("Proxies[%d].Level = %d, want %d", i, proxy.Level, level)
		}
		switch level {
		case 11:
			if proxy.Account != row.MemberAccount || !decimal.Decimal(proxy.HoldRate).IsZero() {
				t.Errorf("member proxy = %+v", proxy)
			}
		case 3:
			if proxy.Account != agentAcc.Account || !decimal.Decimal(proxy.HoldRate).Equal(decimal.NewFromInt(50)) {
				t.Errorf("level 3 proxy = %+v, want account %s hold 50", proxy, agentAcc.Account)
			}
		default:
			if proxy.Account != "" || !decimal.Decimal(proxy.HoldRate).IsZero() {
				t.Errorf("empty level %d proxy = %+v", level, proxy)
			}
		}
	}
	if row.OddsExtension != nil {
		t.Errorf("ordinary OddsExtension = %v, want null", row.OddsExtension)
	}
	if row.HandicapName != "A盘" {
		t.Errorf("HandicapName = %s", row.HandicapName)
	}
	// 游戏列表勾选状态
	checked := 0
	for _, g := range data.GameList {
		if g.IsChecked {
			checked++
		}
	}
	if checked != 1 {
		t.Errorf("勾选游戏数 = %d, want 1", checked)
	}

	// 下级会员自己看不到别人的注单：用另一个无关会员验证
	other := insert(11, 0)
	otherViewer, _ := svc.Account(ctx, other)
	otherData, err := svc.List(ctx, otherViewer, Query{GameIDs: []int{2001}})
	if err != nil {
		t.Fatal(err)
	}
	if otherData.Condition.RecordCount != 0 {
		t.Errorf("无关会员可见注单 = %d, want 0", otherData.Condition.RecordCount)
	}

	// 期号过滤
	byPeriod, err := svc.List(ctx, viewer, Query{PeriodNo: "20261210999", GameIDs: []int{2001}})
	if err != nil || byPeriod.Condition.RecordCount != 1 {
		t.Errorf("期号过滤 = %d, err=%v", byPeriod.Condition.RecordCount, err)
	}
	emptyPeriod, err := svc.List(ctx, viewer, Query{PeriodNo: "20261210000", GameIDs: []int{2001}})
	if err != nil || emptyPeriod.Condition.RecordCount != 0 {
		t.Errorf("不存在期号应 0 行, got %d", emptyPeriod.Condition.RecordCount)
	}
}

func TestMonitorPageInitIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	// 用 2300（快三）验证：盘口 9 个、期号与开奖源一致、分玩法统计与逐项赔率来自真实目录
	init, err := svc.PageInit(ctx, Account{Level: 2}, true, 2300, nil)
	if err != nil {
		t.Fatalf("PageInit: %v", err)
	}
	if init.Level != 2 || len(init.HandicapIds) != 9 {
		t.Errorf("Level/HandicapIds = %d/%v", init.Level, init.HandicapIds)
	}
	if init.MainData.CurrentPeriod.PeriodNo == 0 {
		t.Errorf("CurrentPeriod 期号为空")
	}
	if len(init.MainData.TotalStatData) == 0 {
		t.Errorf("TotalStatData 为空")
	}
	if len(init.MainData.OddsData) < 50 {
		t.Errorf("OddsData 数量 = %d, want ≥50（快三 52 项）", len(init.MainData.OddsData))
	}
	// 赔率应与目录 A 盘一致（无 override 时）
	first := init.MainData.OddsData[0]
	if !decimal.Decimal(first.Odds).IsPositive() {
		t.Errorf("赔率应 > 0: %+v", first)
	}
	if len(init.MainData.SumMoney) != 1 {
		t.Errorf("快三 SumMoney 长度 = %d, want 1（整合）", len(init.MainData.SumMoney))
	}

	// 市场过滤
	filtered, err := svc.PageInit(ctx, Account{Level: 2}, true, 2300, []int{13002})
	if err != nil {
		t.Fatalf("filtered PageInit: %v", err)
	}
	if len(filtered.MainData.TotalStatData) != 1 || filtered.MainData.TotalStatData[0].MarketTypeId != 13002 {
		t.Errorf("市场过滤结果 = %+v", filtered.MainData.TotalStatData)
	}

	// 刷新：无 HandicapIds/PrevPeriod/开奖列表
	refresh, err := svc.PageRefresh(ctx, Account{Level: 2}, true, 2300, nil, 1)
	if err != nil {
		t.Fatalf("PageRefresh: %v", err)
	}
	if refresh.HandicapIds != nil || refresh.PrevPeriod != nil || len(refresh.RecentDrawResultData) != 0 {
		t.Errorf("刷新不应带首屏字段")
	}
	if len(refresh.MainData.OddsData) == 0 {
		t.Errorf("刷新 OddsData 为空")
	}

	// 开奖数据：插入一期后应出现在 RecentDrawResultData 且 PrevPeriod 带开奖号
	period := fmt.Sprintf("2%011d", time.Now().UnixNano()%100000000000)
	if err := tx.Exec(`INSERT INTO draws (game_id, period_no, draw_result, status, draw_time)
		VALUES (2300, ?, '1,2,3', 1, now())`, period).Error; err != nil {
		t.Fatalf("insert draw: %v", err)
	}
	again, err := svc.PageInit(ctx, Account{Level: 2}, true, 2300, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(again.RecentDrawResultData) == 0 {
		t.Fatalf("RecentDrawResultData 为空")
	}
	if again.PrevPeriod == nil || len(again.PrevPeriod.DrawNumber) != 3 {
		t.Errorf("PrevPeriod 开奖号 = %+v", again.PrevPeriod)
	}
	if again.MainData.LastDrawPeriodNo == 0 {
		t.Errorf("LastDrawPeriodNo 为空")
	}
}

func TestMonitorImportedCatalogMarketIDsIntegration(t *testing.T) {
	db := monitorDB(t)
	svc := NewService(db)
	ctx := context.Background()
	for _, gameID := range []int{2001, 2002} {
		for _, tc := range []struct {
			marketID, count, sample int
		}{
			{marketID: 2001, count: 17, sample: 200103},
			{marketID: 2011, count: 10, sample: 201101},
			{marketID: 0, count: 0},
		} {
			page, err := svc.PageRefresh(ctx, Account{}, true, gameID, []int{tc.marketID}, 1)
			if err != nil {
				t.Fatalf("game %d market %d: %v", gameID, tc.marketID, err)
			}
			rows := page.MainData.OddsData
			if len(rows) != tc.count {
				t.Fatalf("game %d market %d: odds rows=%d, want %d", gameID, tc.marketID, len(rows), tc.count)
			}
			found := tc.count == 0
			for _, row := range rows {
				if row.MarketTypeId != tc.marketID {
					t.Fatalf("game %d: filtered market %d returned %d", gameID, tc.marketID, row.MarketTypeId)
				}
				found = found || row.BetNo == tc.sample
			}
			if !found {
				t.Fatalf("game %d market %d: missing bet no %d", gameID, tc.marketID, tc.sample)
			}
		}
	}
}

func TestMonitorKenoDrawAndMissDataIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	if tx.Error != nil {
		t.Fatal(tx.Error)
	}
	defer tx.Rollback()
	if err := tx.Exec(`CREATE TEMP TABLE draws (
		game_id int, period_no text, draw_result text, status int
	) ON COMMIT DROP`).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO draws VALUES
		(2202, '20261210006', '13,14,15,16,17,18,19,20', 0),
		(2202, '20261210005', '13,14,15,16,17,18,19,19', 1),
		(2202, '20261210004', '13,14,15,16,17,18,bad,19,20', 1),
		(2202, '20261210003', '20,01,02,03,04,05,06,07', 1),
		(2202, '20261210002', '08,09,10,11,12,13,14,15', 1),
		(2202, '20261210001', '16,17,18,19,01,02,03,04', 1),
		(2202, '20261209480', '16,17,18,19,01,02,03,04', 1),
		(2202, '20261209478', '16,17,18,19,01,02,03,04', 1),
		(2203, '202612100001', '01,02,03,04,05,06,07,08', 1)`).Error; err != nil {
		t.Fatal(err)
	}

	svc := NewService(tx)
	ctx := context.Background()
	viewer := Account{Level: 2}
	for _, tc := range []struct {
		gameID int
		period int64
		draw   []int
		misses []int
	}{
		{2202, 20261210003, []int{20, 1, 2, 3, 4, 5, 6, 7},
			[]int{0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 0}},
		{2203, 202612100001, []int{1, 2, 3, 4, 5, 6, 7, 8},
			[]int{0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1}},
	} {
		t.Run(fmt.Sprint(tc.gameID), func(t *testing.T) {
			init, err := svc.PageInit(ctx, viewer, true, tc.gameID, nil)
			if err != nil {
				t.Fatal(err)
			}
			if !slices.Equal(init.MissData, tc.misses) {
				t.Errorf("MissData = %v, want %v", init.MissData, tc.misses)
			}
			if init.PrevPeriod == nil || init.PrevPeriod.PeriodNo != tc.period ||
				!slices.Equal(init.PrevPeriod.DrawNumber, tc.draw) || init.MainData.LastDrawPeriodNo != tc.period {
				t.Errorf("PrevPeriod = %+v, LastDrawPeriodNo = %d", init.PrevPeriod, init.MainData.LastDrawPeriodNo)
			}
			if len(init.RecentDrawResultData) != 0 {
				t.Error("快乐彩不应返回 RecentDrawResultData")
			}
			var got struct {
				DoubleDragonData []struct {
					BetNo   int
					Name    string
					CountNo int
				}
			}
			body, err := json.Marshal(init)
			if err != nil {
				t.Fatal(err)
			}
			if err := json.Unmarshal(body, &got); err != nil {
				t.Fatal(err)
			}
			rows := got.DoubleDragonData
			if tc.gameID == 2203 {
				if rows == nil || len(rows) != 0 {
					t.Fatalf("one draw should yield an empty array, got %#v", rows)
				}
				return
			}
			found := false
			for _, row := range rows {
				if row.BetNo == 401302 && row.Name == "第一球 双" && row.CountNo == 4 {
					found = true
				}
			}
			if !found {
				t.Errorf("want four consecutive even first balls across midnight, stopping at missing period: %#v", rows)
			}
		})
	}
}

func TestKenoDragonRunsBreakOnTie(t *testing.T) {
	runs := kenoDragonRuns(2202, [][]int{
		{1, 2, 3, 4, 5, 6, 7, 8},
		{1, 2, 3, 4, 17, 18, 19, 20}, // Total 84: tie for size, even for parity.
		{1, 2, 3, 4, 5, 6, 7, 8},
	})
	hasEven := false
	for _, run := range runs {
		switch run.BetNo {
		case 400201, 400202:
			t.Errorf("total size should not bridge a tie: %+v", run)
		case 400302:
			hasEven = run.CountNo == 3
		}
	}
	if !hasEven {
		t.Error("total parity should count all three even draws")
	}
}

func TestMonitorSumMoneyAndQuickOddsIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	insert := func(level int, parentID int64) int64 {
		var id int64
		name := fmt.Sprintf("mq%d_%d", level, suffix)
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error; err != nil {
			t.Fatal(err)
		}
		return id
	}
	lv1 := insert(2, 0)
	member := insert(11, lv1)
	periodNo := currentPeriodNo(t, ctx, 2001)
	for _, row := range []struct {
		betNo    int
		marketID int
		handicap int
		money    string
	}{
		{200103, 2001, 1, "2"},
		{201201, 2012, 3, "3"},
		{201101, 2011, 1, "5"},
	} {
		if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds,
				bet_money, total_money, handicap_id, bet_status, settle_status, created_at)
			VALUES (?, 2001, ?, ?, ?, 1.9, ?, ?, ?, 1, 0, now())`,
			member, periodNo, row.betNo, row.marketID, row.money, row.money, row.handicap).Error; err != nil {
			t.Fatal(err)
		}
	}
	if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds,
			bet_money, total_money, handicap_id, bet_status, settle_status, created_at)
		VALUES (?, 2001, '19990101001', 200103, 2001, 1.9, 100, 100, 1, 1, 0, now())`, member).Error; err != nil {
		t.Fatal(err)
	}

	viewer, _ := svc.Account(ctx, lv1)
	init, err := svc.PageInit(ctx, viewer, false, 2001, nil)
	if err != nil {
		t.Fatalf("PageInit: %v", err)
	}
	want := []string{"2", "3", "8", "0"}
	if len(init.MainData.SumMoney) != len(want) {
		t.Fatalf("赛车 SumMoney 长度 = %d, want %d", len(init.MainData.SumMoney), len(want))
	}
	for i, expected := range want {
		if !decimal.Decimal(init.MainData.SumMoney[i]).Equal(decimal.RequireFromString(expected)) {
			t.Errorf("SumMoney[%d] = %s, want %s", i, decimal.Decimal(init.MainData.SumMoney[i]), expected)
		}
	}
	requireMarketStatMoney(t, init.MainData.TotalStatData, 2001, decimal.NewFromInt(2))
	requireOddsTotalMoney(t, init.MainData.OddsData, 200103, decimal.NewFromInt(2))

	// 快速调赔：结构 + 一级代理列表
	q, err := svc.QuickOdds(ctx, Account{Level: 0}, true, 2001)
	if err != nil {
		t.Fatalf("QuickOdds: %v", err)
	}
	if q.CurrentGameId != 2001 || len(q.GameList) != 9 {
		t.Errorf("QuickOdds 基础字段: %d/%d", q.CurrentGameId, len(q.GameList))
	}
	found := false
	for _, sub := range q.SubCompanies {
		if sub.MemberId == lv1 {
			found = true
		}
	}
	if !found {
		t.Errorf("SubCompanies 应含一级代理 %d，得到 %+v", lv1, q.SubCompanies)
	}
	if q.OpenSelectedBetNo == nil || q.DrawSelectedBetNo == nil {
		t.Errorf("选中列表应为空数组而非 null")
	}
}

func TestMonitorMarketControlReadbackIntegration(t *testing.T) {
	tx := monitorDB(t).Begin()
	defer tx.Rollback()
	// 该用例只验盘口停押回读：固定时间开盘并清掉人工关盘行，避免期号边界或
	// 人工关盘把 IsPaused 一并置真（IsPaused 现已合并 game_controls）。
	stubMonitorPeriod(t, false)
	if err := tx.Exec(`DELETE FROM game_controls WHERE game_id IN (2001, 2002)`).Error; err != nil {
		t.Fatal(err)
	}
	if err := tx.Exec(`INSERT INTO game_market_controls (game_id, market_type_id, is_paused)
		VALUES (2001, 2012, true), (2002, 2012, false)
		ON CONFLICT (game_id, market_type_id) DO UPDATE SET is_paused = EXCLUDED.is_paused`).Error; err != nil {
		t.Fatal(err)
	}
	for _, game := range []int{2001, 2002} {
		data, err := NewService(tx).PageInit(context.Background(), Account{Level: 2}, true, game, []int{2012})
		if err != nil {
			t.Fatal(err)
		}
		if len(data.MainData.OddsData) != 2 {
			t.Fatalf("game %d: expected both market sides, got %v", game, data.MainData.OddsData)
		}
		for _, row := range data.MainData.OddsData {
			if row.IsPaused != (game == 2001) {
				t.Errorf("game %d row %d: IsPaused=%v", game, row.BetNo, row.IsPaused)
			}
		}
	}
}

func TestMonitorSumMoneyKenoCategoriesIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	var lv1, member int64
	for _, row := range []struct {
		level  int
		parent int64
		name   string
	}{
		{2, 0, fmt.Sprintf("mk2_%d", suffix)},
		{11, 0, fmt.Sprintf("mk11_%d", suffix)},
	} {
		parent := row.parent
		if row.level == 11 {
			parent = lv1
		}
		var id int64
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, row.name, row.name, row.level, parent).Scan(&id).Error; err != nil {
			t.Fatal(err)
		}
		if row.level == 2 {
			lv1 = id
		} else {
			member = id
		}
	}

	periodNo := currentPeriodNo(t, ctx, 2202)
	for _, row := range []struct {
		betNo    int
		marketID int
		money    string
	}{
		{420101, 4201, "11"},
		{400201, 4002, "5"},
		{401101, 4011, "100"},
		{401201, 4012, "7"},
		{402101, 4021, "50"},
		{431000, 4310, "3"},
	} {
		if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds,
				bet_money, total_money, handicap_id, bet_status, settle_status, created_at)
			VALUES (?, 2202, ?, ?, ?, 1.9, ?, ?, 1, 1, 0, now())`,
			member, periodNo, row.betNo, row.marketID, row.money, row.money).Error; err != nil {
			t.Fatal(err)
		}
	}
	if err := tx.Exec(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, odds,
			bet_money, total_money, handicap_id, bet_status, settle_status, created_at)
		VALUES (?, 2202, '19990101001', 431000, 4310, 1.9, 50, 50, 1, 1, 0, now())`, member).Error; err != nil {
		t.Fatal(err)
	}
	viewer, _ := svc.Account(ctx, lv1)
	init, err := svc.PageInit(ctx, viewer, false, 2202, nil)
	if err != nil {
		t.Fatalf("PageInit: %v", err)
	}
	want := []string{"16", "12", "107", "50", "0", "0", "0", "0", "0", "0", "3"}
	if len(init.MainData.SumMoney) != len(want) {
		t.Fatalf("快乐彩 SumMoney 长度 = %d, want %d", len(init.MainData.SumMoney), len(want))
	}
	for i, expected := range want {
		if !decimal.Decimal(init.MainData.SumMoney[i]).Equal(decimal.RequireFromString(expected)) {
			t.Errorf("SumMoney[%d] = %s, want %s", i, decimal.Decimal(init.MainData.SumMoney[i]), expected)
		}
	}
	requireMarketStatMoney(t, init.MainData.TotalStatData, 4310, decimal.NewFromInt(3))
	requireOddsTotalMoney(t, init.MainData.OddsData, 431000, decimal.NewFromInt(3))
}

func TestOpenBetsViewerScopeIntegration(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	seq := 0
	insertAccount := func(level int, parentID int64) int64 {
		var id int64
		seq++
		name := fmt.Sprintf("ob%d_%d_%d", level, suffix, seq)
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error; err != nil {
			t.Fatalf("insert account: %v", err)
		}
		return id
	}
	root := insertAccount(1, 0)
	agentA := insertAccount(2, root)
	memberA := insertAccount(11, agentA)
	agentB := insertAccount(2, root)
	memberB := insertAccount(11, agentB)
	period := fmt.Sprintf("3%011d", suffix%100000000000)
	insertBet := func(memberID int64) int64 {
		var id int64
		if err := tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name, odds,
				bet_money, total_money, water_rate, bet_status, settle_status, created_at)
			VALUES (?, 2001, ?, 200201, 2002, '冠军 大', 2, 2, 2, 0.865, 1, 0, now()) RETURNING id`, memberID, period).
			Scan(&id).Error; err != nil {
			t.Fatalf("insert bet: %v", err)
		}
		return id
	}
	betA := insertBet(memberA)
	betB := insertBet(memberB)

	viewerA, err := svc.Account(ctx, agentA)
	if err != nil {
		t.Fatal(err)
	}
	rowsA, err := svc.OpenBets(ctx, 2001, period, viewerA, false)
	if err != nil {
		t.Fatal(err)
	}
	if len(rowsA) != 1 || rowsA[0].BetID != betA {
		t.Fatalf("agentA rows = %+v, want only bet %d", rowsA, betA)
	}
	viewerB, err := svc.Account(ctx, agentB)
	if err != nil {
		t.Fatal(err)
	}
	rowsB, err := svc.OpenBets(ctx, 2001, period, viewerB, false)
	if err != nil {
		t.Fatal(err)
	}
	if len(rowsB) != 1 || rowsB[0].BetID != betB {
		t.Fatalf("agentB rows = %+v, want only bet %d", rowsB, betB)
	}
	all, err := svc.OpenBets(ctx, 2001, period, Account{}, true)
	if err != nil {
		t.Fatal(err)
	}
	if len(all) != 2 {
		t.Fatalf("admin rows = %d, want 2", len(all))
	}
}

// realBetTokenStub 只承认测试令牌，避免滚单用例误走管理令牌。
type realBetTokenStub struct{ id int64 }

func (s realBetTokenStub) ParseToken(token string) (int64, bool) {
	if token == "riz1409" && s.id != 0 {
		return s.id, true
	}
	return 0, false
}

type realBetHTTPBody struct {
	Status int `json:"Status"`
	Data   struct {
		BetList   json.RawMessage `json:"BetList"`
		Condition struct {
			RecordCount int `json:"RecordCount"`
			PageCount   int `json:"PageCount"`
			PageSize    int `json:"PageSize"`
		} `json:"Condition"`
	} `json:"Data"`
}

func decodeRealBetHTTP(t *testing.T, rec *httptest.ResponseRecorder) (realBetHTTPBody, []map[string]json.RawMessage) {
	t.Helper()
	if rec.Code != http.StatusOK {
		t.Fatalf("HTTP %d body %s", rec.Code, rec.Body.String())
	}
	var body realBetHTTPBody
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("decode: %v body %s", err, rec.Body.String())
	}
	if body.Status != 1 {
		t.Fatalf("Status = %d, want 1; body %s", body.Status, rec.Body.String())
	}
	if len(body.Data.BetList) == 0 || string(body.Data.BetList) == "null" {
		t.Fatalf("BetList = %s, want a JSON array", body.Data.BetList)
	}
	var rows []map[string]json.RawMessage
	if err := json.Unmarshal(body.Data.BetList, &rows); err != nil {
		t.Fatalf("BetList: %v raw %s", err, body.Data.BetList)
	}
	return body, rows
}

func realBetIDs(t *testing.T, rows []map[string]json.RawMessage) []int64 {
	t.Helper()
	ids := make([]int64, 0, len(rows))
	for _, row := range rows {
		raw, ok := row["BetId"]
		if !ok {
			t.Fatalf("row missing BetId: %v", row)
		}
		var id int64
		if err := json.Unmarshal(raw, &id); err != nil {
			t.Fatalf("BetId %s: %v", raw, err)
		}
		ids = append(ids, id)
	}
	return ids
}

func requireIDs(t *testing.T, got []int64, want []int64) {
	t.Helper()
	if len(got) != len(want) {
		t.Fatalf("ids = %v, want %v", got, want)
	}
	for _, id := range want {
		if !slices.Contains(got, id) {
			t.Fatalf("ids = %v, missing %d", got, id)
		}
	}
}

// TestGetRealBetListExcludesSettledSameDay 钉住滚单查询：
// 当日已结、注销、无效注不出现；同日未结有效注仍出现；
// 子树、游戏、期号、玩法、账号、注额筛选不放宽。
// 明细 GetBetList 仍能读到已结行。只有已结行时外层保持空列表契约。
func TestGetRealBetListExcludesSettledSameDay(t *testing.T) {
	db := monitorDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	svc := NewService(tx)
	ctx := context.Background()

	suffix := time.Now().UnixNano()
	seq := 0
	insertAccount := func(level int, parentID int64) (int64, string) {
		t.Helper()
		seq++
		name := fmt.Sprintf("rb%d_%d_%d", level, suffix, seq)
		var id int64
		if err := tx.Raw(`INSERT INTO accounts (account, nickname, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, 0, 1) RETURNING member_id`, name, name, level, parentID).Scan(&id).Error; err != nil {
			t.Fatalf("insert account: %v", err)
		}
		return id, name
	}
	lv1, _ := insertAccount(2, 0)
	agent, _ := insertAccount(3, lv1)
	memberA, accountA := insertAccount(11, agent)
	memberB, _ := insertAccount(11, agent)
	outsiderParent, _ := insertAccount(2, 0)
	outsider, _ := insertAccount(11, outsiderParent)

	period := fmt.Sprintf("8%018d", suffix%1e18)
	otherPeriod := fmt.Sprintf("7%018d", suffix%1e18)
	settledOnlyPeriod := fmt.Sprintf("6%018d", suffix%1e18)
	insertBet := func(memberID int64, gameID int, periodNo string, betNo int, money string, betStatus, settleStatus int) int64 {
		t.Helper()
		var id int64
		if err := tx.Raw(`INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name, odds,
				bet_money, total_money, water_rate, bet_status, settle_status, created_at)
			VALUES (?, ?, ?, ?, 21002, '冠军 双', 1.9, ?, ?, 0.865, ?, ?, now()) RETURNING id`,
			memberID, gameID, periodNo, betNo, money, money, betStatus, settleStatus).Scan(&id).Error; err != nil {
			t.Fatalf("insert bet: %v", err)
		}
		return id
	}
	openMatch := insertBet(memberA, 2001, period, 201302, "2", 1, 0)
	settledSame := insertBet(memberA, 2001, period, 201302, "2", 1, 1)
	voidSame := insertBet(memberA, 2001, period, 201302, "2", 1, 2)
	invalid := insertBet(memberA, 2001, period, 201302, "2", 2, 0)
	otherGame := insertBet(memberA, 2002, period, 201302, "2", 1, 0)
	otherPeriodBet := insertBet(memberA, 2001, otherPeriod, 201302, "2", 1, 0)
	otherBetNo := insertBet(memberA, 2001, period, 201399, "2", 1, 0)
	otherAccount := insertBet(memberB, 2001, period, 201302, "2", 1, 0)
	otherMoney := insertBet(memberA, 2001, period, 201302, "5", 1, 0)
	outsiderBet := insertBet(outsider, 2001, period, 201302, "2", 1, 0)
	settledOnly := insertBet(memberA, 2001, settledOnlyPeriod, 201302, "2", 1, 1)

	viewer, err := svc.Account(ctx, lv1)
	if err != nil || viewer.MemberID != lv1 {
		t.Fatalf("viewer: %+v %v", viewer, err)
	}

	gin.SetMode(gin.TestMode)
	router := gin.New()
	NewHandler(svc, realBetTokenStub{id: lv1}, "riz1409-admin", "").RegisterRoutes(router)

	call := func(path string, admin bool) (realBetHTTPBody, []map[string]json.RawMessage) {
		t.Helper()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		if admin {
			req.Header.Set("X-Admin-Token", "riz1409-admin")
		} else {
			req.Header.Set("Authorization", "Bearer riz1409")
		}
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		return decodeRealBetHTTP(t, rec)
	}

	gameOnly, gameRows := call("/Monitor/GetRealBetList?GameIds=2001", false)
	requireIDs(t, realBetIDs(t, gameRows), []int64{openMatch, otherPeriodBet, otherBetNo, otherAccount, otherMoney})
	if gameOnly.Data.Condition.RecordCount != 5 {
		t.Fatalf("game-only RecordCount = %d, want 5", gameOnly.Data.Condition.RecordCount)
	}

	byPeriod, periodRows := call("/Monitor/GetRealBetList?GameIds=2001&periodNo="+period, false)
	requireIDs(t, realBetIDs(t, periodRows), []int64{openMatch, otherBetNo, otherAccount, otherMoney})
	if byPeriod.Data.Condition.RecordCount != 4 {
		t.Fatalf("period RecordCount = %d, want 4", byPeriod.Data.Condition.RecordCount)
	}

	byPlay, playRows := call("/Monitor/GetRealBetList?GameIds=2001&periodNo="+period+"&betNo=201302", false)
	requireIDs(t, realBetIDs(t, playRows), []int64{openMatch, otherAccount, otherMoney})
	if byPlay.Data.Condition.RecordCount != 3 {
		t.Fatalf("betNo RecordCount = %d, want 3", byPlay.Data.Condition.RecordCount)
	}

	byAccount, accountRows := call("/Monitor/GetRealBetList?GameIds=2001&periodNo="+period+"&betNo=201302&Account="+accountA, false)
	requireIDs(t, realBetIDs(t, accountRows), []int64{openMatch, otherMoney})
	if byAccount.Data.Condition.RecordCount != 2 {
		t.Fatalf("account RecordCount = %d, want 2", byAccount.Data.Condition.RecordCount)
	}

	filtered, filteredRows := call("/Monitor/GetRealBetList?GameIds=2001&periodNo="+period+"&betNo=201302&Account="+accountA+"&betMoney=2", false)
	requireIDs(t, realBetIDs(t, filteredRows), []int64{openMatch})
	if filtered.Data.Condition.RecordCount != 1 || filtered.Data.Condition.PageSize != DefaultPageSize {
		t.Fatalf("filtered count/size = %d/%d", filtered.Data.Condition.RecordCount, filtered.Data.Condition.PageSize)
	}
	for _, key := range detailOnlyKeys {
		if _, ok := filteredRows[0][key]; ok {
			t.Fatalf("rolling row leaked detail key %s", key)
		}
	}
	if len(filteredRows[0]) != len(realBetRowKeys) {
		t.Fatalf("rolling row keys = %d, want %d", len(filteredRows[0]), len(realBetRowKeys))
	}
	for _, key := range realBetRowKeys {
		if _, ok := filteredRows[0][key]; !ok {
			t.Fatalf("rolling row missing %s", key)
		}
	}

	// 这些行与 openMatch 同日、同筛选命中条件，滚单仍不得带出。
	hidden := []int64{settledSame, voidSame, invalid, otherGame, outsiderBet, settledOnly}
	for _, id := range hidden {
		if slices.Contains(realBetIDs(t, filteredRows), id) {
			t.Fatalf("filtered rolling list contains %d", id)
		}
	}

	emptyPath := "/Monitor/GetRealBetList?GameIds=2001&periodNo=" + settledOnlyPeriod
	emptyBody, emptyRows := call(emptyPath, false)
	if len(emptyRows) != 0 || string(emptyBody.Data.BetList) != "[]" {
		t.Fatalf("settled-only BetList = %s", emptyBody.Data.BetList)
	}
	if emptyBody.Data.Condition.RecordCount != 0 || emptyBody.Data.Condition.PageCount != 1 || emptyBody.Data.Condition.PageSize != 30 {
		t.Fatalf("empty condition = %+v", emptyBody.Data.Condition)
	}
	adminEmpty, adminRows := call(emptyPath+"&viewer="+fmt.Sprint(lv1), true)
	if len(adminRows) != 0 || string(adminEmpty.Data.BetList) != "[]" ||
		adminEmpty.Data.Condition.RecordCount != 0 || adminEmpty.Data.Condition.PageCount != 1 || adminEmpty.Data.Condition.PageSize != 30 {
		t.Fatalf("admin settled-only = %s condition %+v", adminEmpty.Data.BetList, adminEmpty.Data.Condition)
	}

	detailPath := "/Monitor/GetBetList?GameIds=2001&periodNo=" + settledOnlyPeriod
	detailBody, detailRows := call(detailPath, false)
	requireIDs(t, realBetIDs(t, detailRows), []int64{settledOnly})
	if detailBody.Data.Condition.RecordCount != 1 {
		t.Fatalf("detail RecordCount = %d, want 1", detailBody.Data.Condition.RecordCount)
	}
	rawStatus, ok := detailRows[0]["SettleStatus"]
	if !ok {
		t.Fatal("GetBetList dropped SettleStatus")
	}
	var settleStatus int
	if err := json.Unmarshal(rawStatus, &settleStatus); err != nil || settleStatus != 1 {
		t.Fatalf("detail SettleStatus = %s err %v", rawStatus, err)
	}
}
