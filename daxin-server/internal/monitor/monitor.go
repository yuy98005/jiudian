package monitor

import (
	"context"
	"fmt"
	"strconv"
	"time"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 即时注单 / 实时滚单（W5）。契约取自真实抓包与前端模板：
//   /Monitor/GetRealBetList：form 序列化 + GameIds(逗号) + betMoney + IsRefresh + pageindex/pagesize
//   /Monitor/GetBetList：pageIndex/pagesize + 下钻参数（注单详情弹窗）
// 行字段取自 daxin-agent/webroot/g/Htmls/Monitor/betlist.html、betdetail.html 的模板变量。

const (
	DefaultPageSize = 30
	MaxPageSize     = 200
)

// Num JSON 数字输出。
type Num decimal.Decimal

func (n Num) MarshalJSON() ([]byte, error) { return []byte(decimal.Decimal(n).String()), nil }

func num(d decimal.Decimal) Num { return Num(d) }

type Account struct {
	MemberID int64  `gorm:"column:member_id"`
	Account  string `gorm:"column:account"`
	ParentID int64  `gorm:"column:parent_id"`
	Level    int    `gorm:"column:member_level"`
}

type Query struct {
	GameIDs   []int
	PageIndex int
	PageSize  int
	PeriodNo  string
	BetNo     int
	Account   string
	BetMoney  decimal.Decimal
	IsRefresh int
	Admin     bool
	// OpenOnly 只给滚单：未结且有效。GetBetList 明细不下这个条件。
	OpenOnly bool
	From     time.Time
	To       time.Time
}

type GameItem struct {
	GameId    int    `json:"GameId"`
	GameName  string `json:"GameName"`
	IsChecked bool   `json:"IsChecked"`
}

type Condition struct {
	GameIds      []int   `json:"GameIds"`
	SubCompanyId int     `json:"SubCompanyId"`
	Account      string  `json:"Account"`
	BetMoney     float64 `json:"BetMoney"`
	IsRefresh    int     `json:"IsRefresh"`
	PageIndex    int     `json:"PageIndex"`
	PageSize     int     `json:"PageSize"`
	RecordCount  int     `json:"RecordCount"`
	PageCount    int     `json:"PageCount"`
}

// Proxy 是滚单 Proxies 的一层。真实样本含 Level，HoldRate 是数字；
// 没有账号或占成时 Account 为空串、HoldRate 为 0，层本身不删除。
type Proxy struct {
	Level    int    `json:"Level"`
	Account  string `json:"Account"`
	HoldRate Num    `json:"HoldRate"`
}

// RealBetRow 是 GetRealBetList 的一行。键集合对齐已取证的普通滚单样本。
// OddsExtension 对普通单保持 null。三连/骰宝的扩展数组未取证，只保留这个字段，不编造内容。
type RealBetRow struct {
	GameId          int     `json:"GameId"`
	GameName        string  `json:"GameName"`
	BetId           int64   `json:"BetId"`
	BetNoFullName   string  `json:"BetNoFullName"`
	BetTime         string  `json:"BetTime"`
	BetMoney        Num     `json:"BetMoney"`
	Odds            Num     `json:"Odds"`
	OddsExtension   *[]Num  `json:"OddsExtension"`
	ReturnWaterRate Num     `json:"ReturnWaterRate"`
	HoldMoney       Num     `json:"HoldMoney"`
	Proxies         []Proxy `json:"Proxies"`
}

// BetRow 是 GetBetList 明细口径。滚单投影只取内嵌的 RealBetRow，不带这些明细键。
type BetRow struct {
	RealBetRow
	MemberAccount string `json:"MemberAccount"`
	HandicapName  string `json:"HandicapName"`
	BetStatus     int    `json:"BetStatus"`
	SellStatus    int    `json:"SellStatus"`
	PeriodNo      string `json:"PeriodNo"`
	ResultStatus  string `json:"ResultStatus"`
	SettleStatus  int    `json:"SettleStatus"`
}

type ListData struct {
	CurrentGameId int        `json:"CurrentGameId"`
	GameList      []GameItem `json:"GameList"`
	Condition     Condition  `json:"Condition"`
	BetList       []BetRow   `json:"BetList"`
}

// RealListData 是 GetRealBetList 的响应体。
type RealListData struct {
	CurrentGameId int          `json:"CurrentGameId"`
	GameList      []GameItem   `json:"GameList"`
	Condition     Condition    `json:"Condition"`
	BetList       []RealBetRow `json:"BetList"`
}

// Real 去掉明细键，供滚单接口使用。
func (d *ListData) Real() *RealListData {
	if d == nil {
		return nil
	}
	rows := make([]RealBetRow, len(d.BetList))
	for i := range d.BetList {
		rows[i] = d.BetList[i].RealBetRow
	}
	return &RealListData{
		CurrentGameId: d.CurrentGameId,
		GameList:      d.GameList,
		Condition:     d.Condition,
		BetList:       rows,
	}
}

type Service struct {
	db *gorm.DB
}

func NewService(db *gorm.DB) *Service { return &Service{db: db} }

func (s *Service) Account(ctx context.Context, id int64) (Account, error) {
	var acc Account
	if err := s.db.WithContext(ctx).
		Raw(`SELECT member_id, account, parent_id, member_level FROM accounts WHERE member_id = ?`, id).
		Scan(&acc).Error; err != nil {
		return Account{}, err
	}
	if acc.MemberID == 0 {
		return Account{}, fmt.Errorf("账号 %d 不存在", id)
	}
	return acc, nil
}

// AccountByName 按账号名查（sim 桥接 cookie 的 id 可能与本地库不同）。
func (s *Service) AccountByName(ctx context.Context, name string) (Account, error) {
	var acc Account
	if err := s.db.WithContext(ctx).
		Raw(`SELECT member_id, account, parent_id, member_level FROM accounts WHERE account = ?`, name).
		Scan(&acc).Error; err != nil {
		return Account{}, err
	}
	if acc.MemberID == 0 {
		return Account{}, fmt.Errorf("账号 %s 不存在", name)
	}
	return acc, nil
}

// Games 游戏列表（带勾选状态）。
func (s *Service) Games(ctx context.Context, checked []int) []GameItem {
	var rows []struct {
		GameID int    `gorm:"column:game_id"`
		Name   string `gorm:"column:name"`
	}
	_ = s.db.WithContext(ctx).Raw(`SELECT game_id, name FROM game_settings ORDER BY game_id`).Scan(&rows).Error
	set := make(map[int]bool, len(checked))
	for _, id := range checked {
		set[id] = true
	}
	out := make([]GameItem, 0, len(rows))
	for _, r := range rows {
		out = append(out, GameItem{GameId: r.GameID, GameName: r.Name, IsChecked: set[r.GameID]})
	}
	return out
}

var monitorLocation = func() *time.Location {
	loc, err := time.LoadLocation("Asia/Shanghai")
	if err != nil {
		return time.FixedZone("Asia/Shanghai", 8*60*60)
	}
	return loc
}()

func monitorDayRange(now time.Time) (time.Time, time.Time) {
	local := now.In(monitorLocation)
	from := time.Date(local.Year(), local.Month(), local.Day(), 0, 0, 0, 0, monitorLocation)
	return from, from.AddDate(0, 0, 1)
}

// OpenBetRow 是即时注单的账房真值行：sim 监控页在 read-source=go 时用它替代
// 本地 bets.json 聚合（结构字段仍由 sim 提供，注额/明细来自这里）。
type OpenBetRow struct {
	BetID     int64             `json:"BetId"`
	MemberID  int64             `json:"MemberId"`
	Account   string            `json:"Account"`
	GameID    int               `json:"GameId"`
	PeriodNo  string            `json:"PeriodNo"`
	BetNo     int               `json:"BetNo"`
	BetNoName string            `json:"BetNoName"`
	Odds      decimal.Decimal   `json:"Odds"`
	BetMoney  decimal.Decimal   `json:"BetMoney"`
	BetTime   string            `json:"BetTime"`
	Hierarchy map[string]string `json:"Hierarchy"`
}

// OpenBets 返回指定游戏+期号的未结注单。代理视角必须限制在查看者分支内。
func (s *Service) OpenBets(ctx context.Context, gameID int, periodNo string, viewer Account, admin bool) ([]OpenBetRow, error) {
	var rows []OpenBetRow
	// GORM Scan 不支持 map 字段，先扫平铺结构再补层级
	var flat []struct {
		BetID     int64           `gorm:"column:bet_id"`
		MemberID  int64           `gorm:"column:member_id"`
		Account   string          `gorm:"column:account"`
		GameID    int             `gorm:"column:game_id"`
		PeriodNo  string          `gorm:"column:period_no"`
		BetNo     int             `gorm:"column:bet_no"`
		BetNoName string          `gorm:"column:bet_no_name"`
		Odds      decimal.Decimal `gorm:"column:odds"`
		BetMoney  decimal.Decimal `gorm:"column:bet_money"`
		BetTime   string          `gorm:"column:bet_time"`
	}
	where := []string{"b.game_id = ?", "b.period_no = ?", "b.settle_status = 0", "b.bet_status = 1"}
	args := []any{gameID, periodNo}
	if !admin && viewer.MemberID != 0 {
		where = append(where, `b.member_id IN (
			WITH RECURSIVE sub AS (
				SELECT ?::bigint AS acc_id
				UNION ALL
				SELECT a.member_id FROM accounts a JOIN sub s ON a.parent_id = s.acc_id
			) SELECT acc_id FROM sub)`)
		args = append(args, viewer.MemberID)
	}
	if err := s.db.WithContext(ctx).Raw(`
		SELECT b.id AS bet_id, b.member_id, a.account, b.game_id, b.period_no, b.bet_no,
		       COALESCE(b.bet_no_name,'') AS bet_no_name, b.odds, b.total_money AS bet_money,
		       to_char(b.created_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD HH24:MI:SS') AS bet_time
		FROM bets b JOIN accounts a ON a.member_id = b.member_id
		WHERE `+joinAnd(where)+`
		ORDER BY b.id`, args...).Scan(&flat).Error; err != nil {
		return nil, err
	}
	rows = make([]OpenBetRow, 0, len(flat))
	for _, f := range flat {
		rows = append(rows, OpenBetRow{
			BetID: f.BetID, MemberID: f.MemberID, Account: f.Account, GameID: f.GameID,
			PeriodNo: f.PeriodNo, BetNo: f.BetNo, BetNoName: f.BetNoName, Odds: f.Odds,
			BetMoney: f.BetMoney, BetTime: f.BetTime,
		})
	}
	if len(rows) == 0 {
		return rows, nil
	}
	var accounts []struct {
		MemberID    int64  `gorm:"column:member_id"`
		Account     string `gorm:"column:account"`
		Custom      string `gorm:"column:custom_account"`
		MemberLevel int    `gorm:"column:member_level"`
		ParentID    int64  `gorm:"column:parent_id"`
	}
	if err := s.db.WithContext(ctx).Raw(
		`SELECT member_id, account, custom_account, member_level, parent_id FROM accounts`).Scan(&accounts).Error; err != nil {
		return nil, err
	}
	byID := make(map[int64]int, len(accounts))
	for i, a := range accounts {
		byID[a.MemberID] = i
	}
	for i := range rows {
		hier := map[string]string{}
		cursor, seen := rows[i].MemberID, 0
		for seen < 12 {
			idx, ok := byID[cursor]
			if !ok {
				break
			}
			parent := accounts[idx].ParentID
			if parent == 0 || parent == cursor {
				break
			}
			pidx, ok := byID[parent]
			if !ok {
				break
			}
			level := accounts[pidx].MemberLevel
			if level >= 2 && level <= 10 {
				name := accounts[pidx].Custom
				if name == "" {
					name = accounts[pidx].Account
				}
				hier["Lv"+strconv.Itoa(level)+"Account"] = name
			}
			cursor = parent
			seen++
		}
		rows[i].Hierarchy = hier
	}
	return rows, nil
}

// List 通用注单查询（GetRealBetList / GetBetList 共用行结构）。
func (s *Service) List(ctx context.Context, viewer Account, q Query) (*ListData, error) {
	pageIndex := q.PageIndex
	if pageIndex <= 0 {
		pageIndex = 1
	}
	pageSize := q.PageSize
	if pageSize <= 0 {
		pageSize = DefaultPageSize
	}
	if pageSize > MaxPageSize {
		pageSize = MaxPageSize
	}
	from, to := q.From, q.To
	if from.IsZero() {
		var defaultTo time.Time
		from, defaultTo = monitorDayRange(time.Now())
		if to.IsZero() {
			to = defaultTo
		}
	} else if to.IsZero() {
		to = from.AddDate(0, 0, 1)
	}

	where := []string{"b.created_at >= ?", "b.created_at < ?"}
	args := []any{from, to}
	if !q.Admin && viewer.MemberID != 0 {
		where = append(where, `b.member_id IN (
			WITH RECURSIVE sub AS (
				SELECT ?::bigint AS acc_id
				UNION ALL
				SELECT a.member_id FROM accounts a JOIN sub s ON a.parent_id = s.acc_id
			) SELECT acc_id FROM sub)`)
		args = append(args, viewer.MemberID)
	}
	if len(q.GameIDs) > 0 {
		where = append(where, "b.game_id IN ("+placeholders(len(q.GameIDs))+")")
		for _, id := range q.GameIDs {
			args = append(args, id)
		}
	}
	if q.PeriodNo != "" && q.PeriodNo != "0" {
		where = append(where, "b.period_no = ?")
		args = append(args, q.PeriodNo)
	}
	if q.BetNo != 0 {
		where = append(where, "b.bet_no = ?")
		args = append(args, q.BetNo)
	}
	if q.Account != "" {
		where = append(where, "a.account = ?")
		args = append(args, q.Account)
	}
	if q.BetMoney.IsPositive() {
		where = append(where, "b.total_money = ?")
		args = append(args, q.BetMoney)
	}
	// 与 OpenBets 相同：settle_status 0 未结、1 已结、2 注销；bet_status 1 才是有效注。
	// 已结和注销离开滚单。注单上没有单独的已开奖列，开奖结果落到注单时结算把 settle_status 写成 1。
	if q.OpenOnly {
		where = append(where, "b.settle_status = 0", "b.bet_status = 1")
	}

	var total int64
	countSQL := "SELECT COUNT(*) FROM bets b JOIN accounts a ON a.member_id = b.member_id WHERE " + joinAnd(where)
	if err := s.db.WithContext(ctx).Raw(countSQL, args...).Scan(&total).Error; err != nil {
		return nil, err
	}

	type rawRow struct {
		ID           int64           `gorm:"column:id"`
		MemberID     int64           `gorm:"column:member_id"`
		GameID       int             `gorm:"column:game_id"`
		GameName     string          `gorm:"column:game_name"`
		PeriodNo     string          `gorm:"column:period_no"`
		BetNo        int             `gorm:"column:bet_no"`
		BetNoName    string          `gorm:"column:bet_no_name"`
		Odds         decimal.Decimal `gorm:"column:odds"`
		TotalMoney   decimal.Decimal `gorm:"column:total_money"`
		WaterRate    decimal.Decimal `gorm:"column:water_rate"`
		HandicapID   int             `gorm:"column:handicap_id"`
		BetStatus    int             `gorm:"column:bet_status"`
		SettleStatus int             `gorm:"column:settle_status"`
		ResultStatus string          `gorm:"column:result_status"`
		MemberAcct   string          `gorm:"column:member_account"`
		HoldMoney    decimal.Decimal `gorm:"column:hold_money"`
		BetTime      string          `gorm:"column:bet_time"`
	}
	// 占位符顺序：sp.level 在 WHERE 之前，LIMIT/OFFSET 在最后
	listArgs := append([]any{viewer.Level}, args...)
	listArgs = append(listArgs, pageSize, (pageIndex-1)*pageSize)
	sql := `SELECT b.id, b.member_id, b.game_id, COALESCE(g.name,'') AS game_name, b.period_no, b.bet_no,
	               b.bet_no_name, b.odds, b.total_money, b.water_rate, b.handicap_id, b.bet_status,
	               b.settle_status, b.result_status, a.account AS member_account,
	               COALESCE(sp.hold_rate * b.total_money / 100, 0) AS hold_money,
	               to_char(b.created_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD HH24:MI:SS') AS bet_time
	        FROM bets b
	        JOIN accounts a ON a.member_id = b.member_id
	        LEFT JOIN game_settings g ON g.game_id = b.game_id
	        LEFT JOIN bet_shares sp ON sp.bet_id = b.id AND sp.level = ?
	        WHERE ` + joinAnd(where) + `
	        ORDER BY b.created_at DESC, b.id DESC
	        LIMIT ? OFFSET ?`
	var raw []rawRow
	if err := s.db.WithContext(ctx).Raw(sql, listArgs...).Scan(&raw).Error; err != nil {
		return nil, err
	}

	ids := make([]int64, 0, len(raw))
	for _, r := range raw {
		ids = append(ids, r.ID)
	}
	sharesByBet := map[int64][]proxyShare{}
	if len(ids) > 0 {
		var shares []struct {
			BetID    int64           `gorm:"column:bet_id"`
			Level    int             `gorm:"column:level"`
			MemberID int64           `gorm:"column:member_id"`
			HoldRate decimal.Decimal `gorm:"column:hold_rate"`
			Account  string          `gorm:"column:account"`
		}
		if err := s.db.WithContext(ctx).Raw(`SELECT bs.bet_id, bs.level, bs.member_id, bs.hold_rate,
				COALESCE(a.account,'') AS account
			FROM bet_shares bs LEFT JOIN accounts a ON a.member_id = bs.member_id
			WHERE bs.bet_id IN (`+placeholders(len(ids))+`) ORDER BY bs.bet_id, bs.level DESC`, int64Args(ids)...).Scan(&shares).Error; err != nil {
			return nil, err
		}
		for _, sh := range shares {
			sharesByBet[sh.BetID] = append(sharesByBet[sh.BetID], proxyShare{
				Level: sh.Level, MemberID: sh.MemberID, Account: sh.Account, HoldRate: sh.HoldRate,
			})
		}
	}

	rows := make([]BetRow, 0, len(raw))
	for _, r := range raw {
		rows = append(rows, assembleDetailRow(viewer.Level, realBetInput{
			GameID: r.GameID, GameName: r.GameName, BetID: r.ID, BetNoFullName: r.BetNoName,
			BetTime: r.BetTime, BetMoney: r.TotalMoney, Odds: r.Odds, ReturnWaterRate: r.WaterRate,
			HoldMoney: r.HoldMoney, MemberAccount: r.MemberAcct, HandicapName: handicapName(r.HandicapID),
			BetStatus: r.BetStatus, PeriodNo: r.PeriodNo, ResultStatus: r.ResultStatus,
			SettleStatus: r.SettleStatus, Shares: sharesByBet[r.ID],
		}))
	}

	current := 0
	if len(q.GameIDs) > 0 {
		current = q.GameIDs[0]
	}
	pageCount := int((total + int64(pageSize) - 1) / int64(pageSize))
	if pageCount == 0 {
		pageCount = 1
	}
	return &ListData{
		CurrentGameId: current,
		GameList:      s.Games(ctx, q.GameIDs),
		Condition: Condition{
			GameIds:     q.GameIDs,
			Account:     q.Account,
			IsRefresh:   q.IsRefresh,
			PageIndex:   pageIndex,
			PageSize:    pageSize,
			RecordCount: int(total),
			PageCount:   pageCount,
		},
		BetList: rows,
	}, nil
}

func placeholders(n int) string {
	out := ""
	for i := 0; i < n; i++ {
		if i > 0 {
			out += ","
		}
		out += "?"
	}
	return out
}

func int64Args(ids []int64) []any {
	out := make([]any, 0, len(ids))
	for _, id := range ids {
		out = append(out, id)
	}
	return out
}

func joinAnd(parts []string) string {
	out := ""
	for i, p := range parts {
		if i > 0 {
			out += " AND "
		}
		out += p
	}
	return out
}

const realBetMemberLevel = 11

// realBetProxyLevels 按查看者层级生成滚单 Proxies。
// 从会员层 11 递减到查看者的下一层（viewerLevel+1），两端都包含。
// 一级代理 viewerLevel=2 因此得到 11、10、…、3。查看者自己这一层不出现。
// viewerLevel<=0 时下一层是 1，公司层留空行，不再把该层整段丢掉。
// viewerLevel>=11 时没有更低的下级，返回空数组。
func realBetProxyLevels(viewerLevel int) []int {
	floor := viewerLevel + 1
	if floor > realBetMemberLevel {
		return []int{}
	}
	if floor < 1 {
		floor = 1
	}
	out := make([]int, 0, realBetMemberLevel-floor+1)
	for level := realBetMemberLevel; level >= floor; level-- {
		out = append(out, level)
	}
	return out
}

type proxyShare struct {
	Level    int
	MemberID int64
	Account  string
	HoldRate decimal.Decimal
}

// buildRealProxies 按层级铺满 Proxies。中间没有账号或占成也保留：
// Account 为空串，HoldRate 为 0。会员层只放会员账号，占成固定为 0（会员不是占成层）。
// 公司/总控虚账户（member_id=0）不写账号，但该层和它的占成数字仍保留。
func buildRealProxies(viewerLevel int, memberAccount string, shares []proxyShare) []Proxy {
	byLevel := make(map[int]proxyShare, len(shares))
	for _, share := range shares {
		byLevel[share.Level] = share
	}
	levels := realBetProxyLevels(viewerLevel)
	out := make([]Proxy, 0, len(levels))
	for _, level := range levels {
		proxy := Proxy{Level: level, HoldRate: num(decimal.Zero)}
		if level == realBetMemberLevel {
			proxy.Account = memberAccount
			out = append(out, proxy)
			continue
		}
		share, ok := byLevel[level]
		if ok {
			if share.MemberID != 0 {
				proxy.Account = share.Account
			}
			proxy.HoldRate = num(share.HoldRate)
		}
		out = append(out, proxy)
	}
	return out
}

type realBetInput struct {
	GameID          int
	GameName        string
	BetID           int64
	BetNoFullName   string
	BetTime         string
	BetMoney        decimal.Decimal
	Odds            decimal.Decimal
	OddsExtension   *[]Num
	ReturnWaterRate decimal.Decimal
	HoldMoney       decimal.Decimal
	MemberAccount   string
	HandicapName    string
	BetStatus       int
	SellStatus      int
	PeriodNo        string
	ResultStatus    string
	SettleStatus    int
	Shares          []proxyShare
}

func assembleDetailRow(viewerLevel int, in realBetInput) BetRow {
	return BetRow{
		RealBetRow: RealBetRow{
			GameId:          in.GameID,
			GameName:        in.GameName,
			BetId:           in.BetID,
			BetNoFullName:   in.BetNoFullName,
			BetTime:         in.BetTime,
			BetMoney:        num(in.BetMoney),
			Odds:            num(in.Odds),
			OddsExtension:   in.OddsExtension,
			ReturnWaterRate: num(in.ReturnWaterRate),
			HoldMoney:       num(in.HoldMoney),
			Proxies:         buildRealProxies(viewerLevel, in.MemberAccount, in.Shares),
		},
		MemberAccount: in.MemberAccount,
		HandicapName:  in.HandicapName,
		BetStatus:     in.BetStatus,
		SellStatus:    in.SellStatus,
		PeriodNo:      in.PeriodNo,
		ResultStatus:  in.ResultStatus,
		SettleStatus:  in.SettleStatus,
	}
}

// handicapName 盘口 1-9 → A-I。
func handicapName(id int) string {
	if id >= 1 && id <= 9 {
		return string(rune('A'+id-1)) + "盘"
	}
	return ""
}

// ParseIDs 逗号分隔的 ID 列表。
func ParseIDs(raw string) []int {
	var out []int
	for _, part := range splitComma(raw) {
		if v, err := strconv.Atoi(part); err == nil && v > 0 {
			out = append(out, v)
		}
	}
	return out
}

func splitComma(raw string) []string {
	var out []string
	cur := ""
	for _, r := range raw {
		if r == ',' {
			out = append(out, cur)
			cur = ""
			continue
		}
		cur += string(r)
	}
	if cur != "" {
		out = append(out, cur)
	}
	return out
}
