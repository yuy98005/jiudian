package monitor

import (
	"context"
	"strconv"
	"strings"
	"time"

	"daxin-server/internal/draw"

	"github.com/shopspring/decimal"
)

// 即时注单页初始化 / 轮询刷新。结构取自真实抓包（agent-2300-normal-batch-b3、agent-exp-monitor5）：
// Data = {Level, IsReadOnly, IsUseQuickOdds, IsAllowSell, HoldSellMoney, HandicapIds, PrevPeriod,
//         ProxyList, RecentDrawResultData, MainData{LastDrawPeriodNo, CurrentPeriod, SumMoney,
//         TotalStatData, OddsData, TodayProfit}}；刷新额外含 DoubleDragonData/MissData（均为 null）。

type PeriodInfo struct {
	PeriodNo       int64 `json:"PeriodNo"`
	PeriodStatus   int   `json:"PeriodStatus"`
	IsOpened       bool  `json:"IsOpened"`
	IsClosed       bool  `json:"IsClosed"`
	IsDrawed       bool  `json:"IsDrawed"`
	IsSettled      bool  `json:"IsSettled"`
	DrawNumber     []int `json:"DrawNumber"`
	CloseCountDown int   `json:"CloseCountDown"`
	DrawCountDown  int   `json:"DrawCountDown"`
}

type RecentDraw struct {
	PeriodNo     int64  `json:"PeriodNo"`
	Ball1        int    `json:"Ball1,omitempty"`
	Ball2        int    `json:"Ball2,omitempty"`
	Ball3        int    `json:"Ball3,omitempty"`
	Ball4        int    `json:"Ball4,omitempty"`
	Ball5        int    `json:"Ball5,omitempty"`
	Ball6        int    `json:"Ball6,omitempty"`
	Ball7        int    `json:"Ball7,omitempty"`
	Ball8        int    `json:"Ball8,omitempty"`
	Ball9        int    `json:"Ball9,omitempty"`
	Ball10       int    `json:"Ball10,omitempty"`
	SumValue     int    `json:"SumValue"`
	BigSmall     string `json:"BigSmall"`
	SingleDouble string `json:"SingleDouble"`
}

type MarketStat struct {
	MarketTypeId   int    `json:"MarketTypeId"`
	MarketTypeName string `json:"MarketTypeName"`
	SumMoney       Num    `json:"SumMoney"`
}

type OddsItem struct {
	MarketTypeId  int  `json:"MarketTypeId"`
	BetNo         int  `json:"BetNo"`
	Odds          Num  `json:"Odds"`
	IsPaused      bool `json:"IsPaused"`
	TotalMoney    Num  `json:"TotalMoney"`
	HoldMoney     Num  `json:"HoldMoney"`
	RiskMoney     Num  `json:"RiskMoney"`
	MaxLoss       Num  `json:"MaxLoss"`
	OddsExtension any  `json:"OddsExtension"`
	Profits       any  `json:"Profits"`
}

type MainData struct {
	LastDrawPeriodNo int64        `json:"LastDrawPeriodNo"`
	CurrentPeriod    PeriodInfo   `json:"CurrentPeriod"`
	SumMoney         []Num        `json:"SumMoney"`
	TotalStatData    []MarketStat `json:"TotalStatData"`
	OddsData         []OddsItem   `json:"OddsData"`
	TodayProfit      Num          `json:"TodayProfit"`
}

type PageData struct {
	Level                int          `json:"Level"`
	IsReadOnly           bool         `json:"IsReadOnly"`
	IsUseQuickOdds       bool         `json:"IsUseQuickOdds"`
	IsAllowSell          bool         `json:"IsAllowSell"`
	HoldSellMoney        Num          `json:"HoldSellMoney"`
	HandicapIds          []int        `json:"HandicapIds"`
	PrevPeriod           *PeriodInfo  `json:"PrevPeriod"`
	ProxyList            any          `json:"ProxyList"`
	RecentDrawResultData []RecentDraw `json:"RecentDrawResultData,omitempty"`
	DoubleDragonData     *[]DragonRun `json:"DoubleDragonData,omitempty"`
	MissData             []int        `json:"MissData,omitempty"`
	MainData             MainData     `json:"MainData"`
}

func marketIDSum(stakes map[int]decimal.Decimal, ids ...int) decimal.Decimal {
	total := decimal.Zero
	for _, id := range ids {
		total = total.Add(stakes[id])
	}
	return total
}

func racingPositionMarkets(first, last int, suffixes ...int) []int {
	out := make([]int, 0, (last-first+1)*len(suffixes))
	for pos := first; pos <= last; pos++ {
		for _, suffix := range suffixes {
			out = append(out, pos*10+suffix)
		}
	}
	return out
}

func racingSumMoney(stakes map[int]decimal.Decimal) []Num {
	liangm := []int{2002, 2003}
	liangm = append(liangm, racingPositionMarkets(201, 210, 2, 3)...)
	liangm = append(liangm, racingPositionMarkets(201, 205, 4)...)
	return []Num{
		num(marketIDSum(stakes, 2001, 2002, 2003)),
		num(marketIDSum(stakes, liangm...)),
		num(marketIDSum(stakes, racingPositionMarkets(201, 205, 1, 2, 3, 4)...)),
		num(marketIDSum(stakes, racingPositionMarkets(206, 210, 1, 2, 3)...)),
	}
}

var kenoSumMoneyGroups = [][]int{
	{4201, 4002, 4003, 4006},
	{4012, 4013, 4016, 4017, 4032, 4033, 4036, 4037, 4052, 4053, 4056, 4057,
		4072, 4073, 4076, 4077, 4022, 4023, 4026, 4027, 4042, 4043, 4046, 4047,
		4062, 4063, 4066, 4067, 4082, 4083, 4086, 4087, 4002, 4003, 4006, 4014, 4024, 4034, 4044},
	{4011, 4012, 4013, 4016, 4017, 4018, 4019, 4014},
	{4021, 4022, 4023, 4026, 4027, 4028, 4029, 4024},
	{4031, 4032, 4033, 4036, 4037, 4038, 4039, 4034},
	{4041, 4042, 4043, 4046, 4047, 4048, 4049, 4044},
	{4051, 4052, 4053, 4056, 4057, 4058, 4059},
	{4061, 4062, 4063, 4066, 4067, 4068, 4069},
	{4071, 4072, 4073, 4076, 4077, 4078, 4079},
	{4081, 4082, 4083, 4086, 4087, 4088, 4089},
	{4310, 4330, 4350, 4360, 4320, 4340},
}

func kenoSumMoney(stakes map[int]decimal.Decimal) []Num {
	out := make([]Num, 0, len(kenoSumMoneyGroups))
	for _, ids := range kenoSumMoneyGroups {
		out = append(out, num(marketIDSum(stakes, ids...)))
	}
	return out
}

func totalMarketStake(stakes map[int]decimal.Decimal) decimal.Decimal {
	total := decimal.Zero
	for _, money := range stakes {
		total = total.Add(money)
	}
	return total
}

func monitorSumMoney(gameID int, stakes map[int]decimal.Decimal) []Num {
	switch gameID {
	case 2001, 2002, 2003:
		return racingSumMoney(stakes)
	case 2202, 2203:
		return kenoSumMoney(stakes)
	default:
		return []Num{num(totalMarketStake(stakes))}
	}
}

// PageInit GET /Monitor/GetPageInit：页面首屏。
func (s *Service) PageInit(ctx context.Context, viewer Account, admin bool, gameID int, marketTypeIDs []int) (*PageData, error) {
	data, err := s.pageData(ctx, viewer, admin, gameID, marketTypeIDs, 0)
	if err != nil {
		return nil, err
	}
	data.HandicapIds = []int{1, 2, 3, 4, 5, 6, 7, 8, 9}
	if gameID == 2202 || gameID == 2203 {
		if err := s.setKenoDrawData(ctx, data, gameID); err != nil {
			return nil, err
		}
		return data, nil
	}
	draws := s.recentDraws(ctx, gameID, 10)
	if len(draws) > 0 {
		data.RecentDrawResultData = draws
		last := draws[0]
		prev := &PeriodInfo{
			PeriodNo:     last.PeriodNo,
			PeriodStatus: 4,
			IsClosed:     true,
			IsSettled:    true,
			DrawNumber:   ballNumbers(last),
		}
		data.PrevPeriod = prev
		data.MainData.LastDrawPeriodNo = last.PeriodNo
	}
	return data, nil
}

// PageRefresh GET /Monitor/GetPageRefresh：轮询刷新（无开奖列表与盘口列表）。
func (s *Service) PageRefresh(ctx context.Context, viewer Account, admin bool, gameID int, marketTypeIDs []int, handicapID int) (*PageData, error) {
	return s.pageData(ctx, viewer, admin, gameID, marketTypeIDs, handicapID)
}

// monitorCurrentPeriod 期号快照来源，测试可替换以固定时间封盘状态。
var monitorCurrentPeriod = func(ctx context.Context, gameID int) (*draw.Period, error) {
	return draw.NewLocal().CurrentPeriod(ctx, gameID)
}

// monitorClosed 合并时间封盘与人工关盘，口径同 sim 监控页的 closed。
func monitorClosed(periodClosed bool, control *draw.GameControl) bool {
	return periodClosed || (control != nil && !control.IsOpen)
}

func (s *Service) pageData(ctx context.Context, viewer Account, admin bool, gameID int, marketTypeIDs []int, handicapID int) (*PageData, error) {
	if gameID == 0 {
		gameID = 2001
	}
	from, to := monitorDayRange(time.Now())

	cur, err := monitorCurrentPeriod(ctx, gameID)
	if err != nil {
		return nil, err
	}
	// 人工关盘（FastClose/管理端收盘）只落 game_controls.is_open，sim 监控页把
	// 时间封盘与人工关盘并成同一个 closed；Go 读接口必须同样合并，否则关盘后
	// 监控仍显示可下注。IsOpened/PeriodStatus 保持原时间口径（sim 恒发 IsOpened=true）。
	control, err := draw.NewGormControlStore(s.db).Get(ctx, gameID)
	if err != nil {
		return nil, err
	}
	closed := monitorClosed(cur.IsClosed, control)
	current := PeriodInfo{
		PeriodNo:       atoi64(cur.PeriodNo),
		PeriodStatus:   map[bool]int{true: 4, false: 1}[cur.IsClosed],
		IsOpened:       !cur.IsClosed,
		IsClosed:       closed,
		CloseCountDown: cur.CloseCD,
		DrawCountDown:  cur.DrawCD,
	}

	where := []string{"b.game_id = ?", "b.period_no = ?"}
	args := []any{gameID, cur.PeriodNo}
	if !admin && viewer.MemberID != 0 {
		where = append(where, `b.member_id IN (
			WITH RECURSIVE sub AS (
				SELECT ?::bigint AS acc_id
				UNION ALL
				SELECT a.member_id FROM accounts a JOIN sub s ON a.parent_id = s.acc_id
			) SELECT acc_id FROM sub)`)
		args = append(args, viewer.MemberID)
	}
	betJoin := "LEFT JOIN bets b ON b.game_id = m.game_id AND b.bet_no = m.bet_no AND " + joinAnd(where)
	// 注意：joinAnd 里的 b.* 条件用于 bets 连接；参数顺序与 SQL 出现顺序一致。

	// 1. 分玩法合计（TotalStatData）
	marketFilter := ""
	var marketArgs []any
	if len(marketTypeIDs) > 0 {
		marketFilter = " AND m.bet_market_id IN (" + placeholders(len(marketTypeIDs)) + ")"
		for _, id := range marketTypeIDs {
			marketArgs = append(marketArgs, id)
		}
	}
	statSQL := `SELECT m.bet_market_id, m.bet_market_name, COALESCE(SUM(b.total_money), 0) AS sum_money
		FROM bet_item_setting_map m
		` + betJoin + `
		WHERE m.game_id = ?` + marketFilter + `
		GROUP BY m.bet_market_id, m.bet_market_name ORDER BY m.bet_market_id`
	statArgs := append(append([]any{}, args...), gameID)
	statArgs = append(statArgs, marketArgs...)
	var stats []struct {
		MarketID   int             `gorm:"column:bet_market_id"`
		MarketName string          `gorm:"column:bet_market_name"`
		SumMoney   decimal.Decimal `gorm:"column:sum_money"`
	}
	if err := s.db.WithContext(ctx).Raw(statSQL, statArgs...).Scan(&stats).Error; err != nil {
		return nil, err
	}
	totalStat := make([]MarketStat, 0, len(stats))
	for _, st := range stats {
		totalStat = append(totalStat, MarketStat{MarketTypeId: st.MarketID, MarketTypeName: st.MarketName, SumMoney: num(st.SumMoney)})
	}

	// 2. 逐投注项赔率与注额（OddsData）
	oddsFilter := ""
	var oddsArgs []any
	if len(marketTypeIDs) > 0 {
		oddsFilter = " AND m.bet_market_id IN (" + placeholders(len(marketTypeIDs)) + ")"
		for _, id := range marketTypeIDs {
			oddsArgs = append(oddsArgs, id)
		}
	}
	handicap := handicapID
	if handicap <= 0 {
		handicap = 1
	}
	oddsSQL := `SELECT m.bet_no, m.bet_market_id, COALESCE(o.odds, om.a_odds) AS odds,
			CASE WHEN mc.is_paused THEN 1 ELSE COALESCE(o.is_paused, 0) END AS is_paused,
			COALESCE(SUM(b.total_money), 0) AS total_money,
			COALESCE(SUM(sp.hold_rate * b.total_money / 100), 0) AS hold_money
		FROM bet_item_setting_map m
		JOIN odds_matrix om ON om.game_id = m.game_id AND om.setting_market_id = m.setting_market_id AND om.handicap_id = ?
		LEFT JOIN game_odds_overrides o ON o.game_id = m.game_id AND o.bet_no = m.bet_no
		LEFT JOIN game_market_controls mc ON mc.game_id = m.game_id AND mc.market_type_id = m.bet_market_id
		` + betJoin + `
		LEFT JOIN bet_shares sp ON sp.bet_id = b.id AND sp.level = ?
		WHERE m.game_id = ?` + oddsFilter + `
		GROUP BY m.bet_no, m.bet_market_id, o.odds, om.a_odds, o.is_paused, mc.is_paused
		ORDER BY m.bet_market_id, m.bet_no`
	oddsArgsFull := []any{handicap}
	oddsArgsFull = append(oddsArgsFull, args...)
	oddsArgsFull = append(oddsArgsFull, viewer.Level, gameID)
	oddsArgsFull = append(oddsArgsFull, oddsArgs...)
	var oddsRows []struct {
		BetNo      int             `gorm:"column:bet_no"`
		MarketID   int             `gorm:"column:bet_market_id"`
		Odds       decimal.Decimal `gorm:"column:odds"`
		IsPaused   int             `gorm:"column:is_paused"`
		TotalMoney decimal.Decimal `gorm:"column:total_money"`
		HoldMoney  decimal.Decimal `gorm:"column:hold_money"`
	}
	if err := s.db.WithContext(ctx).Raw(oddsSQL, oddsArgsFull...).Scan(&oddsRows).Error; err != nil {
		return nil, err
	}
	oddsData := make([]OddsItem, 0, len(oddsRows))
	for _, r := range oddsRows {
		oddsData = append(oddsData, OddsItem{
			MarketTypeId: r.MarketID,
			BetNo:        r.BetNo,
			Odds:         num(r.Odds),
			IsPaused:     r.IsPaused != 0 || closed,
			TotalMoney:   num(r.TotalMoney),
			HoldMoney:    num(r.HoldMoney),
		})
	}

	// 3. 今日盈亏（查看者层）
	var todayProfit decimal.Decimal
	if viewer.MemberID != 0 {
		_ = s.db.WithContext(ctx).Raw(`SELECT COALESCE(SUM(r.profit), 0)
			FROM bet_share_results r JOIN bets b ON b.id = r.bet_id
			WHERE r.level = ? AND b.game_id = ? AND b.created_at >= ? AND b.created_at < ?`,
			viewer.Level, gameID, from, to).Scan(&todayProfit).Error
	}

	// 4. 顶部标签注额（SumMoney 下标 = 前端 monitor 标签，不是 A-I 盘口）。
	var marketRows []struct {
		MarketID int             `gorm:"column:market_type_id"`
		Sum      decimal.Decimal `gorm:"column:sum_money"`
	}
	if err := s.db.WithContext(ctx).Raw(`SELECT b.market_type_id, COALESCE(SUM(b.total_money), 0) AS sum_money
		FROM bets b WHERE `+joinAnd(where)+` GROUP BY b.market_type_id`, args...).Scan(&marketRows).Error; err != nil {
		return nil, err
	}
	stakes := make(map[int]decimal.Decimal, len(marketRows))
	for _, row := range marketRows {
		stakes[row.MarketID] = row.Sum
	}
	sumMoney := monitorSumMoney(gameID, stakes)

	return &PageData{
		Level:       viewer.Level,
		HandicapIds: nil,
		MainData: MainData{
			CurrentPeriod: current,
			SumMoney:      sumMoney,
			TotalStatData: totalStat,
			OddsData:      oddsData,
			TodayProfit:   num(todayProfit),
		},
	}, nil
}

func (s *Service) recentDraws(ctx context.Context, gameID, limit int) []RecentDraw {
	var rows []struct {
		PeriodNo   string `gorm:"column:period_no"`
		DrawResult string `gorm:"column:draw_result"`
	}
	if err := s.db.WithContext(ctx).Raw(`SELECT period_no, draw_result FROM draws
		WHERE game_id = ? ORDER BY period_no DESC LIMIT ?`, gameID, limit).Scan(&rows).Error; err != nil {
		return nil
	}
	out := make([]RecentDraw, 0, len(rows))
	for _, r := range rows {
		nums := parseNumbers(r.DrawResult)
		if len(nums) == 0 {
			continue
		}
		rd := RecentDraw{PeriodNo: atoi64(r.PeriodNo), SumValue: sumInts(nums)}
		assignBalls(&rd, nums)
		rd.BigSmall = map[bool]string{true: "大", false: "小"}[rd.SumValue >= 11]
		rd.SingleDouble = map[bool]string{true: "单", false: "双"}[rd.SumValue%2 == 1]
		out = append(out, rd)
	}
	return out
}

func parseNumbers(raw string) []int {
	var out []int
	for _, part := range strings.Split(raw, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if v, err := strconv.Atoi(part); err == nil {
			out = append(out, v)
		}
	}
	return out
}

func assignBalls(rd *RecentDraw, nums []int) {
	balls := []*int{&rd.Ball1, &rd.Ball2, &rd.Ball3, &rd.Ball4, &rd.Ball5, &rd.Ball6, &rd.Ball7, &rd.Ball8, &rd.Ball9, &rd.Ball10}
	for i, n := range nums {
		if i >= len(balls) {
			break
		}
		*balls[i] = n
	}
}

func ballNumbers(rd RecentDraw) []int {
	all := []int{rd.Ball1, rd.Ball2, rd.Ball3, rd.Ball4, rd.Ball5, rd.Ball6, rd.Ball7, rd.Ball8, rd.Ball9, rd.Ball10}
	out := make([]int, 0, len(all))
	for _, n := range all {
		if n == 0 {
			break
		}
		out = append(out, n)
	}
	return out
}

func sumInts(nums []int) int {
	sum := 0
	for _, n := range nums {
		sum += n
	}
	return sum
}

func atoi64(raw string) int64 {
	v, _ := strconv.ParseInt(raw, 10, 64)
	return v
}

// ============ 快速调赔（GetQuickOdds） ============
// 真实站该接口是权限门槛功能（抓包全部返回 Status 2「当前用户不能查看快速调赔」），
// 没有成功样本；字段取自前端模板 tiaopei.html 消费的 Data.* 变量。
// 开盘跌/开奖跌的设定表尚未实现（W1/W6 SettingOddsReduce），当前返回默认值。

type QuickOddsData struct {
	CurrentGameId     int          `json:"CurrentGameId"`
	GameList          []GameItem   `json:"GameList"`
	IsOpenDrop        bool         `json:"IsOpenDrop"`
	OpenAllDiffOdds   Num          `json:"OpenAllDiffOdds"`
	OpenPartOdds      Num          `json:"OpenPartOdds"`
	OpenSelectedBetNo []int        `json:"OpenSelectedBetNo"`
	IsDrawDrop        bool         `json:"IsDrawDrop"`
	DrawAllDiffOdds   Num          `json:"DrawAllDiffOdds"`
	DrawPartOdds      Num          `json:"DrawPartOdds"`
	DrawSelectedBetNo []int        `json:"DrawSelectedBetNo"`
	SubCompanies      []SubCompany `json:"SubCompanies"`
}

type SubCompany struct {
	MemberId int64  `json:"MemberId"`
	Account  string `json:"Account"`
	Nickname string `json:"Nickname"`
}

// QuickOdds GET /Monitor/GetQuickOdds：快速调赔弹窗（开盘跌/开奖跌设定 + 一级代理列表）。
func (s *Service) QuickOdds(ctx context.Context, viewer Account, admin bool, gameID int) (*QuickOddsData, error) {
	if gameID == 0 {
		gameID = 2001
	}
	subs := make([]SubCompany, 0, 8)
	var rows []struct {
		MemberID int64  `gorm:"column:member_id"`
		Account  string `gorm:"column:account"`
		Nickname string `gorm:"column:nickname"`
	}
	// 一级代理列表：公司视角取全部 parent_id=0 的代理；代理视角取自己的直属代理
	parentID := int64(0)
	if !admin && viewer.MemberID != 0 {
		parentID = viewer.MemberID
	}
	if err := s.db.WithContext(ctx).Raw(`SELECT member_id, account, nickname FROM accounts
		WHERE parent_id = ? AND member_level BETWEEN 2 AND 10 ORDER BY member_id`, parentID).Scan(&rows).Error; err == nil {
		for _, r := range rows {
			subs = append(subs, SubCompany{MemberId: r.MemberID, Account: r.Account, Nickname: r.Nickname})
		}
	}
	return &QuickOddsData{
		CurrentGameId:     gameID,
		GameList:          s.Games(ctx, []int{gameID}),
		OpenSelectedBetNo: []int{},
		DrawSelectedBetNo: []int{},
		SubCompanies:      subs,
	}, nil
}
