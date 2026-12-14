package bet

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"daxin-server/internal/auth"
	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// RIZ-1370 三表写入口隔离演练夹具：一级(2) → agent2(3) → 会员(11, C盘 handicap=3)，
// 另设线外代理 otherAgent 做越权对照。矩阵只造 2001×21002 九格，full_water=3.865，限额 2/50000/300000。
type configWriteFixture struct {
	lv1ID      int64
	agent2ID   int64
	memberID   int64
	otherLv1ID int64
	otherID    int64
}

func seedConfigWriteFixture(t *testing.T, tx *gorm.DB) configWriteFixture {
	t.Helper()
	suffix := time.Now().UnixNano()
	seq := 0
	insert := func(level int, parentID int64, handicap int, balance string) int64 {
		var id int64
		seq++
		name := fmt.Sprintf("cw%d_%d_%d_%d", level, parentID, suffix, seq)
		err := tx.Raw(`INSERT INTO accounts (account, member_level, parent_id, balance, handicap_id)
			VALUES (?, ?, ?, ?, ?) RETURNING member_id`, name, level, parentID, balance, handicap).Scan(&id).Error
		if err != nil {
			t.Fatalf("insert account level %d: %v", level, err)
		}
		return id
	}
	fx := configWriteFixture{}
	fx.lv1ID = insert(2, 0, 1, "0")
	fx.agent2ID = insert(3, fx.lv1ID, 1, "0")
	fx.memberID = insert(11, fx.agent2ID, 3, "1000")
	fx.otherLv1ID = insert(2, 0, 1, "0")
	fx.otherID = insert(3, fx.otherLv1ID, 1, "0")
	for _, row := range []struct {
		id   int64
		rate string
	}{{fx.lv1ID, "90"}, {fx.agent2ID, "50"}} {
		if err := tx.Exec(`INSERT INTO account_hold_line (member_id, balance_group, total_hold_rate) VALUES (?, 1, ?)`,
			row.id, row.rate).Error; err != nil {
			t.Fatal(err)
		}
	}
	// The full regression preloads the catalog. Pin the same fixture in both
	// environments inside the caller's rollback-only transaction.
	if err := tx.Exec(`INSERT INTO bet_item_setting_map (game_id, bet_no, bet_market_id, bet_market_name, item_name, setting_market_id)
		VALUES (2001, 201302, 2002, '两面', '冠军-双', 21002)
		ON CONFLICT (game_id, bet_no) DO UPDATE SET
			bet_market_id = EXCLUDED.bet_market_id, bet_market_name = EXCLUDED.bet_market_name,
			item_name = EXCLUDED.item_name, setting_market_id = EXCLUDED.setting_market_id`).Error; err != nil {
		t.Fatalf("seed setting map: %v", err)
	}
	for handicap := 1; handicap <= 9; handicap++ {
		if err := tx.Exec(`INSERT INTO odds_matrix (game_id, setting_market_id, handicap_id, group_name, a_odds, gap, full_water, max_odds, backend_max_odds, one_bet_min, one_bet_max, one_item_max, updated_by)
			VALUES (2001, 21002, ?, '两面', 1.9, 0, 3.865, 10, 0, 2, 50000, 300000, 'cw-fixture')
			ON CONFLICT (game_id, setting_market_id, handicap_id) DO UPDATE SET
				group_name = EXCLUDED.group_name, a_odds = EXCLUDED.a_odds, gap = EXCLUDED.gap,
				full_water = EXCLUDED.full_water, max_odds = EXCLUDED.max_odds,
				backend_max_odds = EXCLUDED.backend_max_odds, one_bet_min = EXCLUDED.one_bet_min,
				one_bet_max = EXCLUDED.one_bet_max, one_item_max = EXCLUDED.one_item_max,
				updated_by = EXCLUDED.updated_by`, handicap).Error; err != nil {
			t.Fatalf("seed matrix handicap %d: %v", handicap, err)
		}
	}
	if err := tx.Exec(`INSERT INTO game_settings (game_id, name, family) VALUES (2001, 'cw游戏', 'racing') ON CONFLICT (game_id) DO NOTHING`).Error; err != nil {
		t.Fatalf("seed game settings: %v", err)
	}
	return fx
}

const cwAdminToken = "cw-test-admin-token"
const cwJWTSecret = "cw-test-jwt-secret"

func newConfigWriteRouter(t *testing.T, tx *gorm.DB) (*gin.Engine, *ConfigWriteHandler) {
	t.Helper()
	gin.SetMode(gin.TestMode)
	r := gin.New()
	authHandler := auth.NewHandler(nil, cwJWTSecret)
	h := NewConfigWriteHandler(tx, cwAdminToken, authHandler)
	h.now = func() time.Time { return time.Date(2026, 1, 1, 12, 0, 0, 0, time.UTC) }
	h.RegisterRoutes(r)
	return r, h
}

func cwMintToken(t *testing.T, memberID int64) string {
	t.Helper()
	claims := jwt.MapClaims{"mid": memberID, "typ": "access", "iss": "daxin-server",
		"iat": time.Now().Unix(), "exp": time.Now().Add(time.Hour).Unix()}
	token, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString([]byte(cwJWTSecret))
	if err != nil {
		t.Fatal(err)
	}
	return token
}

func cwPost(t *testing.T, r *gin.Engine, path string, payload any, headers map[string]string) (int, map[string]any) {
	t.Helper()
	raw, err := json.Marshal(payload)
	if err != nil {
		t.Fatal(err)
	}
	req := httptest.NewRequest(http.MethodPost, path, bytes.NewReader(raw))
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)
	var out map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
		t.Fatalf("response not json: %s", rec.Body.String())
	}
	return rec.Code, out
}

func cwAdminHeaders() map[string]string { return map[string]string{"X-Admin-Token": cwAdminToken} }

// cwLimitWaterPayload 整盘载荷：九格同率（写入口契约要求提交格集合恰好覆盖矩阵全部盘口格）。
func cwLimitWaterPayload(memberID int64, min, max, itemMax string, waterRate string) map[string]any {
	rate := decimal.RequireFromString(waterRate)
	water := make([]map[string]any, 0, 9)
	for h := 1; h <= 9; h++ {
		water = append(water, map[string]any{"handicapId": h, "waterRate": rate})
	}
	return map[string]any{
		"memberId": memberID, "gameId": 2001, "actor": "cw-test",
		"items": []map[string]any{{
			"settingMarketId": 21002,
			"oneBetMin":       decimal.RequireFromString(min),
			"oneBetMax":       decimal.RequireFromString(max),
			"oneItemMax":      decimal.RequireFromString(itemMax),
			"water":           water,
		}},
	}
}

func newCwBetService(t *testing.T, tx *gorm.DB) *Service {
	t.Helper()
	odds, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	periodNo := "20200101001"
	provider := &fakeDrawProvider{period: &draw.Period{GameID: 2001, PeriodNo: periodNo}}
	svc := NewService(tx, odds, provider)
	svc.now = func() time.Time { return time.Date(2026, 1, 5, 10, 0, 0, 0, time.Local) }
	return svc
}

func cwPlace(t *testing.T, svc *Service, memberID int64, amount string) PlaceItemResult {
	t.Helper()
	outcome, err := svc.Place(context.Background(), memberID, PlaceRequest{
		GameID: 2001, PeriodNo: "20200101001",
		BetItems: []PlaceItem{{
			BetNo: 201302, BetNoFullName: "冠军-双",
			Odds: decimal.RequireFromString("1.9"), BetMoney: decimal.RequireFromString(amount),
		}},
	})
	if err != nil {
		t.Fatalf("place %s: %v", amount, err)
	}
	if len(outcome.Data.BetItems) != 1 {
		t.Fatalf("place %s: outcome %+v", amount, outcome)
	}
	return outcome.Data.BetItems[0]
}

// 验收核心：写入后下注读取路径立即生效（不再回退默认值）。
func TestConfigWriteLimitWaterThenBetEffective(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)
	svc := newCwBetService(t, tx)

	// 写入前：回退矩阵默认（min 2/max 50000）+ 满水 3.865。
	before := cwPlace(t, svc, fx.memberID, "4")
	if before.Status != 1 {
		t.Fatalf("写入前 4 元注应成交（矩阵 min=2）: %+v", before)
	}
	// 每次查询用全新目标 struct：gorm 会把已置主键的目标当成额外等值条件。
	var betRow Bet
	if err := tx.Where("id = ?", before.BetID).First(&betRow).Error; err != nil {
		t.Fatal(err)
	}
	if !betRow.WaterRate.Equal(decimal.RequireFromString("3.865")) {
		t.Fatalf("写入前退水应为满水 3.865，实得 %s", betRow.WaterRate)
	}

	// 管理令牌写入：min 5 / max 100 / item 150，C盘退水 1.5。
	code, resp := cwPost(t, router, "/api/manage/member/limit-water",
		cwLimitWaterPayload(fx.memberID, "5", "100", "150", "1.5"), cwAdminHeaders())
	if code != http.StatusOK || resp["Status"].(float64) != 1 {
		t.Fatalf("写入失败 code=%d resp=%v", code, resp)
	}
	var waterRows int64
	tx.Model(&AccountWater{}).Where("member_id = ? AND game_id = 2001", fx.memberID).Count(&waterRows)
	var limitRow AccountBetLimit
	if err := tx.Where("member_id = ? AND game_id = 2001 AND setting_market_id = 21002", fx.memberID).First(&limitRow).Error; err != nil {
		t.Fatal(err)
	}
	if waterRows != 9 || !limitRow.OneBetMax.Equal(decimal.RequireFromString("100")) {
		t.Fatalf("落库异常 water=%d limit=%+v", waterRows, limitRow)
	}

	// 写入后：同一事务库句柄下重开下注服务，新配置立即生效。
	svcAfter := newCwBetService(t, tx)
	if rejected := cwPlace(t, svcAfter, fx.memberID, "4"); rejected.Status == 1 || rejected.FailReason != "低于单注最低金额" {
		t.Fatalf("4 元注应按新 min=5 拒单: %+v", rejected)
	}
	if rejected := cwPlace(t, svcAfter, fx.memberID, "120"); rejected.Status == 1 || rejected.FailReason != "超过单注最高限额" {
		t.Fatalf("120 元注应按新 max=100 拒单（默认 50000 不再生效）: %+v", rejected)
	}
	accepted := cwPlace(t, svcAfter, fx.memberID, "100")
	if accepted.Status != 1 {
		t.Fatalf("100 元注应成交: %+v", accepted)
	}
	var betRow2 Bet
	if err := tx.Where("id = ?", accepted.BetID).First(&betRow2).Error; err != nil {
		t.Fatal(err)
	}
	if !betRow2.WaterRate.Equal(decimal.RequireFromString("1.5")) {
		t.Fatalf("写入后退水应为配置值 1.5（不再回退满水），实得 %s", betRow2.WaterRate)
	}
	// 单项上限 150：第一注累计 100，再来 100 则 200>150 拒单。
	if rejected := cwPlace(t, svcAfter, fx.memberID, "100"); rejected.Status == 1 || rejected.FailReason != "超过单项最高限额" {
		t.Fatalf("第二注 100 应按单项上限 150 拒单: %+v", rejected)
	}
	t.Logf("write-then-bet: before water=3.865 accepted, after water=1.5 min5/max100/item150 enforced")
}

// 非法值拒绝：参数域、精度、矩阵存在性、上级约束逐项拒绝且不落库。
func TestConfigWriteInvalidValuesRejected(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)

	base := cwLimitWaterPayload(fx.memberID, "2", "100", "150", "1.5")
	mutate := func(fn func(map[string]any)) map[string]any {
		raw, _ := json.Marshal(base)
		var copy map[string]any
		if err := json.Unmarshal(raw, &copy); err != nil {
			t.Fatal(err)
		}
		fn(copy)
		return copy
	}
	firstItem := func(p map[string]any) map[string]any { return p["items"].([]any)[0].(map[string]any) }
	cases := []struct {
		name    string
		payload map[string]any
	}{
		{"负退水率", mutate(func(p map[string]any) { firstItem(p)["water"].([]any)[0].(map[string]any)["waterRate"] = -0.1 })},
		{"退水超上级生效值(满水3.865)", mutate(func(p map[string]any) { firstItem(p)["water"].([]any)[0].(map[string]any)["waterRate"] = 4.0 })},
		{"退水五位小数", mutate(func(p map[string]any) { firstItem(p)["water"].([]any)[0].(map[string]any)["waterRate"] = 0.12345 })},
		{"负限额", mutate(func(p map[string]any) { firstItem(p)["oneBetMax"] = -1 })},
		{"下限高于上限", mutate(func(p map[string]any) { firstItem(p)["oneBetMin"] = 200; firstItem(p)["oneBetMax"] = 100 })},
		{"上限超矩阵默认上限50000", mutate(func(p map[string]any) { firstItem(p)["oneBetMax"] = 60000 })},
		{"下限低于矩阵默认下限2", mutate(func(p map[string]any) { firstItem(p)["oneBetMin"] = 1 })},
		{"未知玩法组", mutate(func(p map[string]any) { firstItem(p)["settingMarketId"] = 99999 })},
		{"盘口编号越界", mutate(func(p map[string]any) { firstItem(p)["water"].([]any)[0].(map[string]any)["handicapId"] = 10 })},
		{"目标账户不存在", mutate(func(p map[string]any) { p["memberId"] = 99999999 })},
		{"游戏未配置", mutate(func(p map[string]any) { p["gameId"] = 9999 })},
		{"空水格", mutate(func(p map[string]any) { firstItem(p)["water"] = []any{} })},
		{"部分提交缺格(复验缺陷契约)", mutate(func(p map[string]any) {
			firstItem(p)["water"] = []any{
				map[string]any{"handicapId": 1, "waterRate": 2.0},
				map[string]any{"handicapId": 3, "waterRate": 1.5},
			}
		})},
		{"同玩法盘口格重复", mutate(func(p map[string]any) {
			w := firstItem(p)["water"].([]any)
			w[1].(map[string]any)["handicapId"] = 1
			firstItem(p)["water"] = w
		})},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			code, resp := cwPost(t, router, "/api/manage/member/limit-water", tc.payload, cwAdminHeaders())
			if code == http.StatusOK {
				t.Fatalf("%s 应拒绝却成功: %v", tc.name, resp)
			}
			if resp["Status"].(float64) != 0 {
				t.Fatalf("%s 响应契约异常: %v", tc.name, resp)
			}
		})
	}
	var waterCount, limitCount int64
	tx.Model(&AccountWater{}).Where("member_id = ?", fx.memberID).Count(&waterCount)
	tx.Model(&AccountBetLimit{}).Where("member_id = ?", fx.memberID).Count(&limitCount)
	if waterCount != 0 || limitCount != 0 {
		t.Fatalf("非法写入不得落库 water=%d limit=%d", waterCount, limitCount)
	}
	t.Logf("invalid-value rejection: %d cases all non-200, zero rows persisted", len(cases))
}

// 上级约束链条：父级显式配置取代矩阵默认成为子的上限。
func TestConfigWriteParentCapChain(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)

	// 先给上级 agent2 写：退水 2.0、单注上限 80（自身受矩阵默认约束，2.0≤3.865、80≤50000 合法）。
	code, resp := cwPost(t, router, "/api/manage/member/limit-water",
		cwLimitWaterPayload(fx.agent2ID, "2", "80", "150", "2.0"), cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("上级写入失败 code=%d resp=%v", code, resp)
	}
	// 子退水 3.0 低于满水但高于父显式 2.0 → 拒绝。
	code, resp = cwPost(t, router, "/api/manage/member/limit-water",
		cwLimitWaterPayload(fx.memberID, "2", "50", "100", "3.0"), cwAdminHeaders())
	if code == http.StatusOK {
		t.Fatalf("子退水 3.0 超过父显式 2.0 应拒绝: %v", resp)
	}
	// 子上限 100 超过父显式 80 → 拒绝。
	code, resp = cwPost(t, router, "/api/manage/member/limit-water",
		cwLimitWaterPayload(fx.memberID, "2", "100", "100", "1.0"), cwAdminHeaders())
	if code == http.StatusOK {
		t.Fatalf("子上限 100 超过父显式 80 应拒绝: %v", resp)
	}
	// 子退水 1.5 ≤ 2.0、上限 50 ≤ 80 → 接受。
	code, resp = cwPost(t, router, "/api/manage/member/limit-water",
		cwLimitWaterPayload(fx.memberID, "2", "50", "100", "1.5"), cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("合规子配置应接受 code=%d resp=%v", code, resp)
	}
	t.Logf("parent-cap chain: child>parent-explicit rejected both water and limit, compliant accepted")
}

// 越权写入拒绝：无凭据 401、非子孙 403、严格祖先放行。
func TestConfigWriteAuthorization(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)
	payload := cwLimitWaterPayload(fx.memberID, "2", "100", "150", "1.5")

	code, _ := cwPost(t, router, "/api/manage/member/limit-water", payload, nil)
	if code != http.StatusUnauthorized {
		t.Fatalf("无凭据应 401，实得 %d", code)
	}
	code, _ = cwPost(t, router, "/api/manage/member/limit-water", payload, map[string]string{"X-Admin-Token": "wrong"})
	if code != http.StatusUnauthorized {
		t.Fatalf("错令牌应 401，实得 %d", code)
	}
	// 会员本人不是自己的严格祖先 → 403。
	bearer := map[string]string{"Authorization": "Bearer " + cwMintToken(t, fx.memberID)}
	code, _ = cwPost(t, router, "/api/manage/member/limit-water", payload, bearer)
	if code != http.StatusForbidden {
		t.Fatalf("本人写自己应 403，实得 %d", code)
	}
	// 线外代理 → 403。
	bearer = map[string]string{"Authorization": "Bearer " + cwMintToken(t, fx.otherID)}
	code, _ = cwPost(t, router, "/api/manage/member/limit-water", payload, bearer)
	if code != http.StatusForbidden {
		t.Fatalf("线外代理应 403，实得 %d", code)
	}
	// 直属上级 agent2 → 放行。
	bearer = map[string]string{"Authorization": "Bearer " + cwMintToken(t, fx.agent2ID)}
	code, resp := cwPost(t, router, "/api/manage/member/limit-water", payload, bearer)
	if code != http.StatusOK {
		t.Fatalf("直属上级应放行 code=%d resp=%v", code, resp)
	}
	// 隔级祖先 lv1 同样放行（合规运营场景）。
	other := cwLimitWaterPayload(fx.agent2ID, "2", "100", "150", "1.5")
	bearer = map[string]string{"Authorization": "Bearer " + cwMintToken(t, fx.lv1ID)}
	code, resp = cwPost(t, router, "/api/manage/member/limit-water", other, bearer)
	if code != http.StatusOK {
		t.Fatalf("隔级祖先应放行 code=%d resp=%v", code, resp)
	}
	t.Logf("authorization: no-cred/wrong-token 401, self/offline-agent 403, parent+grandparent accepted")
}

// 过渡期 sim/Go member_id 可能不同：写穿必须按账号名解析到同一 Go 账户，
// 不能以 sim 数字 ID 直接定位；两边同时给出且冲突时必须拒绝。
func TestConfigWriteResolvesMismatchedMemberIDByAccount(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)

	var target struct {
		Account string
	}
	if err := tx.Raw(`SELECT account FROM accounts WHERE member_id = ?`, fx.memberID).Scan(&target).Error; err != nil {
		t.Fatal(err)
	}
	staleID := fx.memberID + 1000000

	payload := cwLimitWaterPayload(staleID, "2", "100", "150", "1.5")
	payload["account"] = target.Account
	code, resp := cwPost(t, router, "/api/manage/member/limit-water", payload, cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("账号名兜底写入退水限额失败 code=%d resp=%v", code, resp)
	}
	var limitCount int64
	tx.Model(&AccountBetLimit{}).Where("member_id = ?", fx.memberID).Count(&limitCount)
	if limitCount != 1 {
		t.Fatalf("退水限额应落到 Go member_id=%d，行数=%d", fx.memberID, limitCount)
	}

	hold := map[string]any{
		"memberId": staleID, "account": target.Account, "actor": "cw-test",
		"items": []map[string]any{{
			"gameId": 2001, "parentHoldRate": decimal.RequireFromString("30"),
			"interceptHoldRate": decimal.Zero, "isInterceptHold": false,
		}},
	}
	code, resp = cwPost(t, router, "/api/manage/member/hold", hold, cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("账号名兜底写入占成失败 code=%d resp=%v", code, resp)
	}

	// 代理 JWT 鉴权也必须按解析后的 Go member_id 判断祖先，而不是按 sim 旧数字 ID。
	agentPayload := cwLimitWaterPayload(staleID, "2", "100", "150", "1.5")
	agentPayload["account"] = target.Account
	bearer := map[string]string{"Authorization": "Bearer " + cwMintToken(t, fx.agent2ID)}
	code, resp = cwPost(t, router, "/api/manage/member/limit-water", agentPayload, bearer)
	if code != http.StatusOK {
		t.Fatalf("代理 JWT 账号名兜底写入失败 code=%d resp=%v", code, resp)
	}
	var holdCount int64
	tx.Model(&AccountParentHold{}).Where("child_member_id = ?", fx.memberID).Count(&holdCount)
	if holdCount != 1 {
		t.Fatalf("占成应落到 Go member_id=%d，行数=%d", fx.memberID, holdCount)
	}

	var otherAccount string
	if err := tx.Raw(`SELECT account FROM accounts WHERE member_id = ?`, fx.otherID).Scan(&otherAccount).Error; err != nil {
		t.Fatal(err)
	}
	conflict := cwLimitWaterPayload(fx.memberID, "2", "100", "150", "1.5")
	conflict["account"] = otherAccount
	code, resp = cwPost(t, router, "/api/manage/member/limit-water", conflict, cwAdminHeaders())
	if code == http.StatusOK {
		t.Fatalf("member_id 与账号指向不同账户必须拒绝: %v", resp)
	}
	t.Logf("stale sim member id resolved by account for limit-water and hold; conflicting refs rejected")
}

// 占成按游戏单独设 + 生效时间制：两次写入各留版本，新注吃最新生效行。
func TestConfigWriteParentHoldVersioning(t *testing.T) {
	db := betIntegrationDB(t)
	tx := db.Begin()
	defer tx.Rollback()
	fx := seedConfigWriteFixture(t, tx)
	router, _ := newConfigWriteRouter(t, tx)

	holdPayload := func(rate string) map[string]any {
		return map[string]any{
			"memberId": fx.memberID, "actor": "cw-test",
			"items": []map[string]any{{
				"gameId": 2001, "parentHoldRate": decimal.RequireFromString(rate),
				"interceptHoldRate": decimal.Zero, "isInterceptHold": false,
			}},
		}
	}
	code, resp := cwPost(t, router, "/api/manage/member/hold", holdPayload("30"), cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("占成写入失败 code=%d resp=%v", code, resp)
	}
	// 第一注：agent2（level 3）占成 30。
	svc := newCwBetService(t, tx)
	first := cwPlace(t, svc, fx.memberID, "10")
	if first.Status != 1 {
		t.Fatalf("第一注应成交: %+v", first)
	}
	holdOf := func(betID uint64) string {
		var share BetShare
		if err := tx.Where("bet_id = ? AND level = 3", betID).First(&share).Error; err != nil {
			t.Fatalf("bet %d 缺 level3 分账行: %v", betID, err)
		}
		return share.HoldRate.String()
	}
	if got := holdOf(first.BetID); got != "30" {
		t.Fatalf("第一注 level3 占成应为 30，实得 %s", got)
	}
	// 调整占成 45：追加新版本行，历史行保留。
	code, resp = cwPost(t, router, "/api/manage/member/hold", holdPayload("45"), cwAdminHeaders())
	if code != http.StatusOK {
		t.Fatalf("第二次占成写入失败 code=%d resp=%v", code, resp)
	}
	var versionCount int64
	tx.Model(&AccountParentHold{}).Where("child_member_id = ? AND game_id = 2001", fx.memberID).Count(&versionCount)
	if versionCount != 2 {
		t.Fatalf("应保留两个生效版本，实得 %d", versionCount)
	}
	svc2 := newCwBetService(t, tx)
	second := cwPlace(t, svc2, fx.memberID, "10")
	if second.Status != 1 {
		t.Fatalf("第二注应成交: %+v", second)
	}
	if got := holdOf(second.BetID); got != "45" {
		t.Fatalf("第二注 level3 占成应为最新生效 45，实得 %s", got)
	}
	if got := holdOf(first.BetID); got != "30" {
		t.Fatalf("历史注单分账快照不得被改写，实得 %s", got)
	}
	// 非法占成拒绝。
	for _, bad := range []string{"101", "-1", "0.12345"} {
		code, resp = cwPost(t, router, "/api/manage/member/hold", holdPayload(bad), cwAdminHeaders())
		if code == http.StatusOK {
			t.Fatalf("占成 %s 应拒绝: %v", bad, resp)
		}
	}
	tx.Model(&AccountParentHold{}).Where("child_member_id = ? AND game_id = 2001", fx.memberID).Count(&versionCount)
	if versionCount != 2 {
		t.Fatalf("非法占成不得落库，版本数应为 2，实得 %d", versionCount)
	}
	t.Logf("parent-hold versioning: v1=30 then v2=45, bet shares follow latest effective, history immutable, invalid rejected")
}
