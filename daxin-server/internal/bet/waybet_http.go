package bet

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"strconv"
	"strings"

	"daxin-server/internal/draw"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

var errWayBetMissing = errors.New("方案不存在")
var errWayBetParams = errors.New("方式投参数错误")

func (h *Handler) RegisterWayBetRoutes(r *gin.Engine) {
	register := func(method, action string, f func(*gin.Context, int64) (any, error)) {
		handler := func(c *gin.Context) {
			member, ok := h.memberID(c)
			if !ok {
				c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Data": "token 无效"})
				return
			}
			db := h.service.db.WithContext(c.Request.Context())
			var account accountMoneyRow
			err := db.Select("member_id", "member_level").Take(&account, "member_id = ?", member).Error
			switch {
			case errors.Is(err, gorm.ErrRecordNotFound) || err == nil && account.MemberLevel != 11:
				c.JSON(http.StatusForbidden, gin.H{"Status": 0, "Data": "会员权限不足"})
				return
			case err != nil:
				h.wayBetError(c, err)
				return
			}
			c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 64<<10)
			data, err := f(c, member)
			if err != nil {
				h.wayBetError(c, err)
				return
			}
			c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": data})
		}
		path := "/WayBet/" + action
		for _, p := range []string{path, strings.ToLower(path)} {
			r.Handle(method, p, handler)
			r.Handle(method, p+"/", handler)
		}
	}
	register(http.MethodGet, "List", func(c *gin.Context, member int64) (any, error) { return h.wayBetList(c, member, false) })
	register(http.MethodGet, "AllList", func(c *gin.Context, member int64) (any, error) { return h.wayBetList(c, member, true) })
	register(http.MethodGet, "Detail", func(c *gin.Context, member int64) (any, error) { return h.wayBetRead(c, member, 0) })
	for kind := 1; kind < len(wayBetKinds); kind++ {
		k := kind
		register(http.MethodGet, "Get"+wayBetKinds[k]+"Detail", func(c *gin.Context, member int64) (any, error) { return h.wayBetRead(c, member, k) })
		register(http.MethodPost, "Create"+wayBetKinds[k], func(c *gin.Context, member int64) (any, error) { return nil, h.wayBetSave(c, member, k, false) })
		register(http.MethodPost, "Update"+wayBetKinds[k], func(c *gin.Context, member int64) (any, error) { return nil, h.wayBetSave(c, member, k, true) })
	}
	register(http.MethodPost, "SuspendOrRun", func(c *gin.Context, member int64) (any, error) { return nil, h.wayBetBatch(c, member, false, false) })
	register(http.MethodPost, "SwitchRunStatus", func(c *gin.Context, member int64) (any, error) { return nil, h.wayBetBatch(c, member, true, false) })
	register(http.MethodPost, "Delete", func(c *gin.Context, member int64) (any, error) { return nil, h.wayBetBatch(c, member, false, true) })
}

type wayBetInputError struct{ error }

func wayBetGame(c *gin.Context) int {
	explicit := firstNonEmpty(c.Query("GameId"), c.Query("gameid"), c.Query("gameId"), c.Query("game_id"),
		c.PostForm("GameId"), c.PostForm("gameId"), c.PostForm("gameid"), c.PostForm("game_id"))
	if explicit != "" {
		id, _ := strconv.Atoi(explicit)
		return id
	}
	hostLabel, _, _ := strings.Cut(c.Request.Host, ".")
	if id, err := strconv.Atoi(hostLabel); err == nil {
		if _, ok := draw.GameType(id); ok {
			return id
		}
	}
	if ref, err := url.Parse(c.Request.Referer()); err == nil && strings.EqualFold(ref.Host, c.Request.Host) {
		q := ref.Query()
		if id, err := strconv.Atoi(firstNonEmpty(q.Get("GameId"), q.Get("gameid"), q.Get("gameId"))); err == nil {
			if _, ok := draw.GameType(id); ok {
				return id
			}
		}
	}
	cookie, _ := c.Cookie("daxin_game_id")
	gameCookie, _ := c.Cookie("GameId")
	id, _ := strconv.Atoi(firstNonEmpty(c.GetHeader("X-Game-Id"), cookie, gameCookie))
	return id
}

func (h *Handler) wayBetError(c *gin.Context, err error) {
	var input wayBetInputError
	if errors.Is(err, errWayBetMissing) || errors.Is(err, errWayBetParams) || errors.As(err, &input) {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": err.Error()})
		return
	}
	log.Printf("waybet %s: %v", c.FullPath(), err)
	c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Data": "方式投系统错误"})
}

func (h *Handler) wayBetSave(c *gin.Context, member int64, kind int, update bool) error {
	game := wayBetGame(c)
	family, ok := draw.GameType(game)
	if !ok || kind > wayBetFamilyMax[family] {
		return errWayBetParams
	}
	cfg, err := decodeWayBet([]byte(firstNonEmpty(c.PostForm("data"), c.PostForm("Data"))))
	if err != nil || update && cfg.SettingID <= 0 {
		return errWayBetParams
	}
	if err := h.service.validateWayBet(game, family, kind, &cfg); err != nil {
		return wayBetInputError{err}
	}
	id := int64(cfg.SettingID)
	cfg.SettingID = 0
	raw, err := json.Marshal(cfg)
	if err != nil {
		return err
	}
	db := h.service.db.WithContext(c.Request.Context())
	if !update {
		return db.Exec(`INSERT INTO waybet_settings(member_id, game_id, kind, config) VALUES (?, ?, ?, ?::jsonb)`,
			member, game, kind, string(raw)).Error
	}
	return db.Transaction(func(tx *gorm.DB) error {
		// An edit changes the revision, resets ladder state, and keeps any
		// prior period claim so an already placed order cannot be repeated.
		res := tx.Exec(`UPDATE waybet_settings SET config = ?::jsonb, revision = revision + 1
			WHERE id = ? AND member_id = ? AND game_id = ? AND kind = ? AND deleted_at IS NULL`,
			string(raw), id, member, game, kind)
		if res.Error != nil {
			return res.Error
		}
		if res.RowsAffected != 1 {
			return errWayBetMissing
		}
		return tx.Exec("DELETE FROM waybet_progress WHERE setting_id = ?", id).Error
	})
}

func (h *Handler) wayBetRead(c *gin.Context, member int64, kind int) (any, error) {
	id, err := strconv.ParseInt(firstNonEmpty(c.Query("Id"), c.Query("id")), 10, 64)
	game := wayBetGame(c)
	if err != nil || id <= 0 || kind != 0 && game == 0 {
		return nil, errWayBetParams
	}
	db := h.service.db.WithContext(c.Request.Context()).Where("member_id = ? AND id = ? AND deleted_at IS NULL", member, id)
	if game != 0 {
		db = db.Where("game_id = ?", game)
	}
	if kind != 0 {
		db = db.Where("kind = ?", kind)
	}
	var row wayBetSetting
	if err := db.Take(&row).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, errWayBetMissing
		}
		return nil, err
	}
	cfg, err := decodeWayBet(row.Config)
	if err != nil {
		return nil, err
	}
	if kind == 0 {
		return wayBetDisplayDetails(row, cfg), nil
	}
	cfg.SettingID = wayInt(row.ID)
	return struct {
		wayBetConfig
		GameID    int  `json:"GameId"`
		WayBetID  int  `json:"WayBetId"`
		IsEnabled bool `json:"IsEnabled"`
	}{cfg, row.GameID, row.Kind, row.Enabled}, nil
}

func (h *Handler) wayBetList(c *gin.Context, member int64, all bool) (any, error) {
	db := h.service.db.WithContext(c.Request.Context())
	q := db.Where("member_id = ? AND deleted_at IS NULL", member)
	data := gin.H{}
	if !all {
		game := wayBetGame(c)
		if _, ok := draw.GameType(game); !ok {
			return nil, errWayBetParams
		}
		data["GameId"] = game
		q = q.Where("game_id = ?", game)
	}
	var settings []wayBetSetting
	if err := q.Order("id").Find(&settings).Error; err != nil {
		return nil, err
	}
	rows := make([]gin.H, 0, len(settings))
	data["Settings"] = rows
	if len(settings) == 0 {
		return data, nil
	}
	ids := make([]int64, 0, len(settings))
	for _, row := range settings {
		ids = append(ids, row.ID)
	}
	totals, err := wayBetProfit(db, ids, h.service.now())
	if err != nil {
		return nil, err
	}
	for _, row := range settings {
		cfg, err := decodeWayBet(row.Config)
		if err != nil {
			return nil, err
		}
		ladder, err := cfg.ladder()
		if err != nil {
			return nil, err
		}
		var name any
		game := 0
		if all {
			game, name = row.GameID, draw.GameName(row.GameID)
		}
		rows = append(rows, gin.H{
			"GameId": game, "GameName": name, "SettingId": row.ID, "SettingName": cfg.SettingName,
			"WayBetId": row.Kind, "WayBetName": wayBetNames[row.Kind], "PlayTypeId": 0,
			"BetMoney": ladder[0].String(), "MaxWinMoney": cfg.MaxWinMoney, "MaxLoseMoney": cfg.MaxLoseMoney,
			"IsEnabled": row.Enabled, "TodayProfitMoney": totals[row.ID], "Details": wayBetDisplayDetails(row, cfg),
		})
	}
	data["Settings"] = rows
	return data, nil
}

func (h *Handler) wayBetBatch(c *gin.Context, member int64, all, remove bool) error {
	wanted := make(map[int64]int)
	if all {
		var groups map[int][]wayInt
		if err := json.Unmarshal([]byte(c.PostForm("Data")), &groups); err != nil {
			return errWayBetParams
		}
		for game, ids := range groups {
			if _, ok := draw.GameType(game); !ok {
				return errWayBetParams
			}
			for _, id := range ids {
				if old := wanted[int64(id)]; old != 0 && old != game {
					return errWayBetParams
				}
				wanted[int64(id)] = game
			}
		}
	} else {
		var ids []wayInt
		if err := json.Unmarshal([]byte(c.PostForm("SettingIds")), &ids); err != nil {
			return errWayBetParams
		}
		game := 0
		if !remove {
			game = wayBetGame(c)
			if _, ok := draw.GameType(game); !ok {
				return errWayBetParams
			}
		}
		for _, id := range ids {
			wanted[int64(id)] = game
		}
	}
	if len(wanted) == 0 || len(wanted) > 200 {
		return errWayBetParams
	}
	ids := make([]int64, 0, len(wanted))
	for id := range wanted {
		if id <= 0 {
			return errWayBetParams
		}
		ids = append(ids, id)
	}
	status := c.PostForm("Status")
	if !remove && status != "0" && status != "1" {
		return errWayBetParams
	}
	return h.service.db.WithContext(c.Request.Context()).Transaction(func(tx *gorm.DB) error {
		var rows []wayBetSetting
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).Where("member_id = ? AND id IN ? AND deleted_at IS NULL", member, ids).
			Order("id").Find(&rows).Error; err != nil {
			return err
		}
		if len(rows) != len(wanted) {
			return errWayBetMissing
		}
		for _, row := range rows {
			if expected := wanted[row.ID]; expected != 0 && row.GameID != expected {
				return errWayBetMissing
			}
		}
		updates := map[string]any{"enabled": status == "1"}
		if remove {
			updates["enabled"], updates["deleted_at"] = false, h.service.now()
		}
		return tx.Model(&wayBetSetting{}).Where("member_id = ? AND id IN ?", member, ids).Updates(updates).Error
	})
}

var wayBetPositionNames = [...][]string{
	nil,
	{"", "冠军", "亚军", "第三名", "第四名", "第五名", "第六名", "第七名", "第八名", "第九名", "第十名", "冠亚"},
	{"", "第一球", "第二球", "第三球", "第四球", "第五球", "总和"},
	{"总和", "第一球", "第二球", "第三球", "第四球", "第五球", "第六球", "第七球", "第八球"},
	{"", "总和", "点数", "围骰", "三军", "长牌", "短牌"},
}
var wayBetCategories = [...]string{"", "大小", "单双", "龙虎", "尾大小", "合单双", "总和大小", "总和单双", "总和尾大小"}

func wayBetOptionLabel(family, bn int) string {
	if family != 4 {
		tail := bn % 100
		name := map[int][2]string{2: {"大", "小"}, 3: {"单", "双"}, 4: {"龙", "虎"}, 6: {"尾大", "尾小"}, 7: {"合单", "合双"}}[(bn/100)%10]
		if tail >= 1 && tail <= 2 && name[0] != "" {
			return name[tail-1]
		}
		if bn%1000 == 403 {
			return "和"
		}
		return strconv.Itoa(tail)
	}
	switch k3MarketType(bn) {
	case 13002, 13003:
		return [...]string{"大", "小", "单", "双"}[((bn/100)%10-2)*2+(bn%100-1)]
	case 13010:
		return "全骰"
	case 13011:
		return strconv.Itoa(bn % 1000)
	case 13021:
		return strconv.Itoa((bn / 100) % 10)
	default:
		return strconv.Itoa(bn % 100)
	}
}

func wayBetOrderName(family, bn int) string {
	var pos int
	if family == 4 {
		switch k3MarketType(bn) {
		case 13002, 13003:
			pos = 1
		case 13001:
			pos = 2
		case 13010, 13011:
			pos = 3
		case 13021:
			pos = 4
		case 13030:
			pos = 5
		case 13037:
			pos = 6
		}
	} else {
		pos = bn/1000 - [...]int{0, 200, 100, 400}[family]
		if pos == 0 && family < 3 {
			pos = len(wayBetPositionNames[family]) - 1
		}
	}
	return wayBetPositionNames[family][pos] + " " + wayBetOptionLabel(family, bn)
}

func wayBetDisplayDetails(row wayBetSetting, cfg wayBetConfig) []gin.H {
	f, _ := draw.GameType(row.GameID)
	details := make([]gin.H, 0)
	category := func(n int) string {
		if f <= 2 && row.Kind == 3 && (n == 4 || n == 5) {
			return wayBetPositionNames[f][len(wayBetPositionNames[f])-1] + wayBetCategories[n-3]
		}
		return wayBetCategories[n]
	}
	appendDetail := func(p int, options []wayInt, positive *wayBool) {
		labels := make([]string, 0, len(options))
		for _, opt := range options {
			if row.Kind == 2 {
				labels = append(labels, category(int(opt)))
			} else {
				labels = append(labels, wayBetOptionLabel(f, wayPositionBetNo(f, p, int(opt), row.Kind == 4)))
			}
		}
		content := strings.Join(labels, "、")
		if positive != nil {
			if *positive {
				content += "（正跟）"
			} else {
				content += "（反跟）"
			}
		}
		details = append(details, gin.H{"Position": wayBetPositionNames[f][p], "Content": content})
	}
	switch row.Kind {
	case 1, 2:
		for _, d := range cfg.Details {
			appendDetail(int(*d.Position), d.BetOption, d.Positive)
		}
	case 3:
		var labels []string
		for _, cat := range cfg.DoubleType {
			labels = append(labels, category(int(cat)))
		}
		details = append(details, gin.H{"Position": "两面类型", "Content": strings.Join(labels, "、")})
	case 4:
		appendDetail(int(*cfg.Position), cfg.BetOption, nil)
	case 5:
		var labels []string
		for _, opt := range cfg.BetOption {
			labels = append(labels, fmt.Sprint(opt))
		}
		details = append(details, gin.H{"Position": fmt.Sprintf("车号 %d", cfg.CarNo), "Content": strings.Join(labels, "、")})
	}
	return details
}
