package bet

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"golang.org/x/crypto/bcrypt"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type followHTTP struct {
	*Handler
	localKey *rsa.PrivateKey
}

// The deployed local template may send Info using the sim RSA key. Go's
// same-site API also accepts MemberId for the authenticated owner's subtree.
func (h *Handler) RegisterFollowBetRoutes(r *gin.Engine, localKeyFile string) error {
	f := followHTTP{Handler: h}
	if localKeyFile != "" {
		raw, err := os.ReadFile(localKeyFile)
		if err != nil {
			return err
		}
		block, _ := pem.Decode(raw)
		if block == nil {
			return errors.New("invalid follow bet local RSA key")
		}
		key, err := x509.ParsePKCS8PrivateKey(block.Bytes)
		if err != nil {
			key, err = x509.ParsePKCS1PrivateKey(block.Bytes)
		}
		f.localKey, _ = key.(*rsa.PrivateKey)
		if err != nil || f.localKey == nil {
			return errors.New("invalid follow bet local RSA key")
		}
	}
	g := r.Group("/FollowBet", f.agent)
	g.GET("/GetFollowBetList", f.list)
	g.GET("/GetFollowBetDetail", f.detail)
	g.GET("/GetFollowBetLog", f.logs)
	g.POST("/AddFollowBetSetting", func(c *gin.Context) { f.save(c, true) })
	g.POST("/UpdateFollowBetSetting", func(c *gin.Context) { f.save(c, false) })
	g.POST("/ChangeStatus", func(c *gin.Context) { f.change(c, false) })
	for _, path := range []string{"/DeleteFollowBetSetting/", "/DeleteFollowBetSetting"} {
		g.POST(path, func(c *gin.Context) { f.change(c, true) })
	}
	return nil
}

func followResponse(c *gin.Context, data any) {
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
}

type followInputError string

func (e followInputError) Error() string { return string(e) }

func followFailure(c *gin.Context, err error) {
	msg := "跟投操作失败"
	var input followInputError
	if errors.As(err, &input) {
		msg = input.Error()
	} else if errors.Is(err, gorm.ErrRecordNotFound) {
		msg = "跟投设置不存在"
	}
	c.JSON(http.StatusOK, gin.H{"Status": 2, "Message": msg, "Data": msg})
}

func (f followHTTP) db(c *gin.Context) *gorm.DB {
	return f.service.db.WithContext(c.Request.Context())
}

func (f followHTTP) agent(c *gin.Context) {
	var id int64
	var ok bool
	if token, bearer := strings.CutPrefix(c.GetHeader("Authorization"), "Bearer "); bearer {
		id, ok = f.auth.ParseToken(token)
	} else if parser, supported := f.auth.(interface {
		ParseBridgeFor(string, string, ...string) (int64, string, bool)
	}); supported {
		cookie, _ := c.Cookie("daxin_go_session")
		var name string
		id, name, ok = parser.ParseBridgeFor(cookie, f.bridgeSecret, "agent")
		if ok {
			var account accountMoneyRow
			ok = name != "" && f.db(c).Select("member_id").Where("account = ?", name).Take(&account).Error == nil
			id = account.MemberID
		}
	}
	var account accountMoneyRow
	if !ok || id <= 0 || f.db(c).First(&account, id).Error != nil ||
		account.MemberLevel < 1 || account.MemberLevel >= 11 {
		c.AbortWithStatusJSON(http.StatusUnauthorized, gin.H{"Status": 2, "Message": "代理登录已失效"})
		return
	}
	if reason, err := accountChainBlock(f.db(c), account, false); err != nil || reason != "" {
		c.AbortWithStatusJSON(http.StatusForbidden, gin.H{"Status": 2, "Message": "代理账号不可用"})
		return
	}
	c.Set("followBetOwner", id)
	c.Next()
}

func followOwner(c *gin.Context) int64 { return c.MustGet("followBetOwner").(int64) }

type followAccountView struct {
	MemberID    int64 `json:"MemberId"`
	MemberLevel int
	Account     string
	Nickname    string
	Balance     decimal.Decimal `json:"-"`
	Credit      decimal.Decimal `json:"-"`
	IsDisabled  bool
	IsPaused    bool
}

func followScope(tx *gorm.DB, ownerID int64) ([]followAccountView, error) {
	rows := []followAccountView{}
	err := tx.Raw(`
		WITH RECURSIVE tree AS (
			SELECT member_id FROM accounts WHERE member_id = ?
			UNION
			SELECT a.member_id FROM accounts a JOIN tree t ON t.member_id = a.parent_id
		)
		SELECT a.member_id, a.member_level, a.account, a.nickname, a.balance, a.credit, a.is_disabled, a.is_paused
		FROM accounts a JOIN tree t USING (member_id)
		WHERE a.member_id <> ? AND a.member_level BETWEEN 1 AND 11 ORDER BY a.member_id`, ownerID, ownerID).Scan(&rows).Error
	return rows, err
}

func followOwned(tx *gorm.DB, owner, id int64) *gorm.DB {
	return tx.Where("owner_id = ? AND id = ? AND deleted_at IS NULL", owner, id)
}

func followStatus(enabled bool) int {
	if enabled {
		return 1
	}
	return 0
}

func followStatusText(enabled bool) string {
	if enabled {
		return "跟投中"
	}
	return "未启动"
}

func followID(c *gin.Context) (int64, error) {
	raw := firstNonEmpty(c.Query("FollowBetSettingId"), c.Query("followBetSettingId"), c.PostForm("followBetSettingId"))
	if raw == "" {
		return 0, nil
	}
	id, err := strconv.ParseInt(raw, 10, 64)
	if err != nil || id < 0 {
		return 0, followInputError("跟投设置编号无效")
	}
	return id, nil
}

func (f followHTTP) list(c *gin.Context) {
	db := f.db(c)
	var settings []followSetting
	if err := db.Where("owner_id = ? AND deleted_at IS NULL", followOwner(c)).Order("id").Find(&settings).Error; err != nil {
		followFailure(c, err)
		return
	}
	scope, err := followScope(db, followOwner(c))
	if err != nil {
		followFailure(c, err)
		return
	}
	accounts := make(map[int64]followAccountView, len(scope))
	for _, a := range scope {
		accounts[a.MemberID] = a
	}
	details := make([]gin.H, 0, len(settings))
	for _, setting := range settings {
		var members []followMember
		if err := db.Where("setting_id = ?", setting.ID).Find(&members).Error; err != nil {
			followFailure(c, err)
			return
		}
		var targetCredit, targetBalance, memberCredit, memberBalance, profit decimal.Decimal
		for _, id := range setting.Targets {
			targetCredit = targetCredit.Add(accounts[id].Credit)
			targetBalance = targetBalance.Add(accounts[id].Balance)
		}
		for _, member := range members {
			memberCredit = memberCredit.Add(accounts[member.MemberID].Credit)
			memberBalance = memberBalance.Add(accounts[member.MemberID].Balance)
		}
		if err := db.Raw(`SELECT COALESCE(sum(b.net_profit_money),0) FROM follow_bet_logs l
			CROSS JOIN LATERAL jsonb_array_elements_text(l.bet_ids) AS copy(id)
			JOIN bets b ON b.id = copy.id::bigint
			WHERE l.setting_id = ? AND l.kind = 'generated' AND b.settle_status = 1`, setting.ID).Row().Scan(&profit); err != nil {
			followFailure(c, err)
			return
		}
		details = append(details, gin.H{
			"FollowBetSettingId": setting.ID, "FollowBetName": setting.Name, "FollowBetRate": setting.Rate,
			"FollowBetStatus": followStatus(setting.Enabled), "SwitchingTime": 0,
			"TargetCredit": targetCredit, "TargetBalance": targetBalance, "MemberCredit": memberCredit,
			"MemberBalance": memberBalance, "MemberProfit": profit,
			"TargetCreditMarkSixTw": 0, "TargetBalanceMarkSixTw": 0, "MemberCreditMarkSixTw": 0, "MemberBalanceMarkSixTw": 0,
		})
	}
	followResponse(c, gin.H{"Details": details})
}

func (f followHTTP) detail(c *gin.Context) {
	id, err := followID(c)
	if err != nil {
		followFailure(c, err)
		return
	}
	db, owner := f.db(c), followOwner(c)
	var setting followSetting
	var members []followMember
	if id != 0 {
		err = followOwned(db, owner, id).Take(&setting).Error
		if err == nil {
			err = db.Where("setting_id = ?", id).Order("position").Find(&members).Error
		}
		if err != nil {
			followFailure(c, err)
			return
		}
	}
	targets, err := followScope(db, owner)
	if err != nil {
		followFailure(c, err)
		return
	}
	accounts := make(map[int64]followAccountView, len(targets))
	for _, a := range targets {
		accounts[a.MemberID] = a
	}
	items := make([]gin.H, 0, len(members))
	for _, m := range members {
		a, allowed := accounts[m.MemberID]
		if allowed {
			items = append(items, gin.H{"MemberId": m.MemberID, "SystemName": a.Nickname, "Account": a.Account,
				"SafeCode": "****", "DispatchRate": m.DispatchRate, "FollowBetDisabled": m.Disabled})
		}
	}
	followResponse(c, gin.H{
		"FollowBetSettingId": setting.ID, "FollowBetName": setting.Name, "FollowBetStatus": followStatus(setting.Enabled),
		"FollowBetRate": setting.Rate, "FollowBetOrientation": setting.Orientation, "FollowBetTargetIds": setting.Targets,
		"GameIds": setting.Games, "Targets": targets, "FollowBetMembers": items,
	})
}

type followSaveInput struct {
	ID          json.Number   `json:"FollowBetSettingId"`
	Name        string        `json:"FollowBetName"`
	Rate        json.Number   `json:"FollowBetRate"`
	Orientation json.Number   `json:"FollowBetOrientation"`
	Targets     []json.Number `json:"FollowBetTargetIds"`
	Games       []json.Number `json:"GameIds"`
	Members     []struct {
		ID           json.Number `json:"MemberId"`
		Info         string
		DispatchRate *decimal.Decimal
	} `json:"FollowBetMembers"`
}

func (f followHTTP) secretInfo(info string) ([]string, bool) {
	if f.localKey == nil || len(info) > 4096 {
		return nil, false
	}
	var plain []byte
	for _, block := range strings.Fields(info) {
		ciphertext, err := hex.DecodeString(block)
		if err != nil || len(ciphertext) != f.localKey.Size() {
			return nil, false
		}
		part, err := rsa.DecryptPKCS1v15(rand.Reader, f.localKey, ciphertext)
		if err != nil {
			return nil, false
		}
		plain = append(plain, part...)
	}
	parts := strings.Split(string(plain), ",")
	if len(parts) != 3 {
		return nil, false
	}
	for i := range parts {
		value, err := url.PathUnescape(parts[i])
		if err != nil {
			return nil, false
		}
		parts[i] = value
	}
	return parts, parts[0] != "" && parts[2] != ""
}

func (f followHTTP) allocations(tx *gorm.DB, in followSaveInput, scope map[int64]followAccountView, old map[int64]followMember) ([]followMember, error) {
	if len(in.Members) < 1 || len(in.Members) > 5 {
		return nil, followInputError("投注会员必须为1至5名")
	}
	seen := map[int64]bool{}
	var total decimal.Decimal
	var members []followMember
	hundred := decimal.NewFromInt(100)
	for i, input := range in.Members {
		id, _ := input.ID.Int64()
		if input.Info != "" {
			parts, ok := f.secretInfo(input.Info)
			if !ok || id != 0 {
				return nil, followInputError("投注会员资料无效")
			}
			for k, a := range scope {
				if a.Account == parts[0] {
					id = k
					break
				}
			}
			if id <= 0 || scope[id].MemberLevel != 11 {
				return nil, followInputError("投注会员资料无效")
			}
			if parts[1] != "" {
				var hash string
				if err := tx.Raw(`SELECT password_hash FROM accounts WHERE member_id = ?`, id).Row().Scan(&hash); err != nil {
					return nil, err
				}
				if bcrypt.CompareHashAndPassword([]byte(hash), []byte(parts[1])) != nil {
					return nil, followInputError("投注会员资料无效")
				}
			} else if old[id].MemberID == 0 {
				return nil, followInputError("投注会员资料无效")
			}
		}
		if input.DispatchRate == nil {
			return nil, followInputError("投注会员分配比例无效")
		}
		rate := *input.DispatchRate
		if scope[id].MemberLevel != 11 || seen[id] || rate.Exponent() < -18 || rate.Exponent() > 3 || rate.IsNegative() || rate.GreaterThan(hundred) {
			return nil, followInputError("投注会员或分配比例无效")
		}
		total = total.Add(rate)
		seen[id] = true
		members = append(members, followMember{MemberID: id, DispatchRate: rate, Disabled: old[id].Disabled, Position: i})
	}
	if !total.Equal(hundred) {
		return nil, followInputError("投注会员分配比例总和不等于100")
	}
	return members, nil
}

func (f followHTTP) save(c *gin.Context, create bool) {
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 128<<10)
	if err := c.Request.ParseForm(); err != nil {
		followFailure(c, followInputError("跟投参数错误"))
		return
	}
	var input followSaveInput
	if err := json.Unmarshal([]byte(c.Request.PostForm.Get("Data")), &input); err != nil {
		followFailure(c, followInputError("跟投参数错误"))
		return
	}
	id, idErr := input.ID.Int64()
	rate, rateErr := input.Rate.Int64()
	orientation, orientationErr := input.Orientation.Int64()
	name := strings.TrimSpace(input.Name)
	if idErr != nil || (create && id != 0) || (!create && id <= 0) ||
		rateErr != nil || rate < 1 || rate > 999999 || orientationErr != nil ||
		(orientation != 1 && orientation != 2) || name == "" || utf8.RuneCountInString(name) > 16 ||
		len(input.Targets) == 0 || len(input.Games) == 0 {
		followFailure(c, followInputError("跟投参数错误"))
		return
	}
	owner := followOwner(c)
	err := f.db(c).Transaction(func(tx *gorm.DB) error {
		var setting followSetting
		if create {
			var account accountMoneyRow
			if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).First(&account, owner).Error; err != nil {
				return err
			}
			var count int64
			if err := tx.Model(&setting).Where("owner_id = ? AND deleted_at IS NULL", owner).Count(&count).Error; err != nil {
				return err
			}
			if count >= 5 {
				return followInputError("跟投配置最多增加五条")
			}
			setting.OwnerID, setting.Revision = owner, 1
		} else if err := followOwned(tx, owner, id).Clauses(clause.Locking{Strength: "UPDATE"}).Take(&setting).Error; err != nil {
			return err
		}
		accounts, err := followScope(tx, owner)
		if err != nil {
			return err
		}
		scope := make(map[int64]followAccountView, len(accounts))
		for _, a := range accounts {
			scope[a.MemberID] = a
		}
		setting.Name, setting.Rate, setting.Orientation = name, int(rate), int(orientation)
		setting.Games, setting.Targets = nil, nil
		seen := map[int64]bool{}
		for _, x := range input.Targets {
			target, err := x.Int64()
			if err != nil || scope[target].MemberID == 0 {
				return followInputError("跟投对象不在所属代理范围")
			}
			if !seen[target] {
				setting.Targets = append(setting.Targets, target)
				seen[target] = true
			}
		}
		clear(seen)
		for _, x := range input.Games {
			game, err := x.Int64()
			if _, supported := draw.GameType(int(game)); err != nil || !supported {
				return followInputError("跟投游戏无效")
			}
			if !seen[game] {
				setting.Games = append(setting.Games, int(game))
				seen[game] = true
			}
		}
		old := map[int64]followMember{}
		if !create {
			var rows []followMember
			if err := tx.Where("setting_id = ?", setting.ID).Find(&rows).Error; err != nil {
				return err
			}
			for _, row := range rows {
				old[row.MemberID] = row
			}
		}
		members, err := f.allocations(tx, input, scope, old)
		if err != nil {
			return err
		}
		before, action := followStatusText(setting.Enabled), "修改跟投设置"
		if create {
			before, action = "-", "新增跟投设置"
			if err := tx.Create(&setting).Error; err != nil {
				return err
			}
		} else {
			setting.Revision++
			if err := tx.Save(&setting).Error; err != nil {
				return err
			}
			if err := tx.Where("setting_id = ?", setting.ID).Delete(&followMember{}).Error; err != nil {
				return err
			}
		}
		for i := range members {
			members[i].SettingID = setting.ID
		}
		if err := tx.Create(&members).Error; err != nil {
			return err
		}
		return recordFollowStatus(tx, setting, before, followStatusText(setting.Enabled), action, nil)
	})
	if err != nil {
		followFailure(c, err)
		return
	}
	followResponse(c, "")
}

func (f followHTTP) change(c *gin.Context, remove bool) {
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 8<<10)
	if err := c.Request.ParseForm(); err != nil {
		followFailure(c, followInputError("跟投参数错误"))
		return
	}
	id, err := followID(c)
	status := c.PostForm("followBetStatus")
	if err != nil || id <= 0 || (!remove && status != "0" && status != "1") {
		followFailure(c, followInputError("跟投参数错误"))
		return
	}
	err = f.db(c).Transaction(func(tx *gorm.DB) error {
		var setting followSetting
		if err := followOwned(tx, followOwner(c), id).Clauses(clause.Locking{Strength: "UPDATE"}).Take(&setting).Error; err != nil {
			return err
		}
		before := followStatusText(setting.Enabled)
		enabled := !remove && status == "1"
		if !remove && enabled == setting.Enabled {
			return nil
		}
		setting.Enabled = enabled
		setting.Revision++
		action, after := "变更跟投状态", followStatusText(enabled)
		if remove {
			now := f.service.now()
			setting.DeletedAt = &now
			action, after = "删除跟投设置", "已删除"
		}
		if err := tx.Save(&setting).Error; err != nil {
			return err
		}
		return recordFollowStatus(tx, setting, before, after, action, nil)
	})
	if err != nil {
		followFailure(c, err)
		return
	}
	followResponse(c, "操作成功")
}

var followLocation = time.FixedZone("CST", 8*60*60)

func (f followHTTP) logs(c *gin.Context) {
	id, err := followID(c)
	gameText := firstNonEmpty(c.Query("GameId"), c.Query("gameId"), "0")
	game, gameErr := strconv.Atoi(gameText)
	_, validGame := draw.GameType(game)
	if err != nil || id < 0 || gameErr != nil || (game != 0 && !validGame) {
		followFailure(c, followInputError("跟投日志参数错误"))
		return
	}
	date := firstNonEmpty(c.Query("LogDate"), c.Query("logDate"), f.service.now().In(followLocation).Format(time.DateOnly))
	day, err := time.ParseInLocation(time.DateOnly, date, followLocation)
	if err != nil {
		followFailure(c, followInputError("跟投日志日期错误"))
		return
	}
	page, _ := strconv.Atoi(c.Query("pageindex"))
	size, _ := strconv.Atoi(c.Query("pagesize"))
	page = min(max(page, 1), 1000000)
	if size <= 0 {
		size = 30
	}
	size = min(size, 100)
	q := f.db(c).Model(&followLog{}).
		Joins("JOIN follow_bet_settings s ON s.id = follow_bet_logs.setting_id").
		Where("s.owner_id = ? AND game_id = ? AND kind <> 'pending' AND created_at >= ? AND created_at < ?",
			followOwner(c), game, day, day.AddDate(0, 0, 1))
	if id > 0 {
		q = q.Where("setting_id = ?", id)
	}
	var count int64
	if err := q.Count(&count).Error; err != nil {
		followFailure(c, err)
		return
	}
	var rows []followLog
	if err := q.Order("created_at DESC, follow_bet_logs.id DESC").Limit(size).Offset((page - 1) * size).Find(&rows).Error; err != nil {
		followFailure(c, err)
		return
	}
	details := make([]gin.H, 0, len(rows))
	for _, row := range rows {
		kind := "状态变化"
		if row.GameID != 0 {
			kind = "跟投注单"
		}
		details = append(details, gin.H{
			"FollowBetName": row.SettingName, "LogType": kind, "BeforeStatus": row.BeforeStatus, "AfterStatus": row.AfterStatus,
			"Description": row.Description, "CreatedTime": row.CreatedAt.In(followLocation).Format(time.DateTime),
			"SourceBetId": row.SourceBetID, "MemberId": row.MemberID, "BetIds": row.BetIDs,
		})
	}
	followResponse(c, gin.H{"FollowBetSettingId": id, "LogDate": date, "DataList": details, "PageIndex": page,
		"PageSize": size, "PageCount": max(1, (count+int64(size)-1)/int64(size)), "RecordCount": count})
}
