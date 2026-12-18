package bet

import (
	"crypto/subtle"
	"errors"
	"fmt"
	"net/http"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// ConfigWriteHandler 账户配置写入口（退水/限额/占成三表，B 组写入口缺失补齐）。
// 语义对齐 sim 代理侧配置：退水率按盘口逐格、限额按玩法（设置组）、占成按每个游戏单独设。
// 双通道鉴权：管理令牌全量；代理 JWT 仅限自身下线子孙（越权拒绝）。
// 值约束对齐 schema 注释「≤ 父账户」：以直接上级生效值（显式行优先、缺省矩阵默认）为上限。
type ConfigWriteHandler struct {
	db       *gorm.DB
	adminKey string
	auth     tokenParser
	now      func() time.Time
}

type tokenParser interface {
	ParseToken(token string) (int64, bool)
}

func NewConfigWriteHandler(db *gorm.DB, adminKey string, auth tokenParser) *ConfigWriteHandler {
	return &ConfigWriteHandler{db: db, adminKey: adminKey, auth: auth, now: time.Now}
}

func (h *ConfigWriteHandler) configFail(c *gin.Context, status int, msg string) {
	c.JSON(status, gin.H{"Status": 0, "Message": msg})
}

// authorizeTarget 判定调用方是否可写目标账户配置。返回解析后的目标账户与操作者标识。
// 管理令牌 -> "admin:<actor 参数>"；代理 JWT -> "agent:<member_id>"（须为目标的严格祖先）。
// 过渡期 sim/Go member_id 可能不同：member_id 优先、账号名兜底；两者同时存在但指向不同账户时拒绝。
func (h *ConfigWriteHandler) authorizeTarget(c *gin.Context, targetMemberID int64, accountName, actor string) (*accountMoneyRow, string, bool) {
	resolve := func() (*accountMoneyRow, bool) {
		target, err := h.resolveTargetAccount(c, targetMemberID, accountName)
		if err != nil {
			status := http.StatusInternalServerError
			if strings.Contains(err.Error(), "不一致") {
				status = http.StatusBadRequest
			}
			h.configFail(c, status, "账户解析失败："+err.Error())
			return nil, false
		}
		if target == nil {
			h.configFail(c, http.StatusBadRequest, "写入失败：目标账户不存在")
			return nil, false
		}
		return target, true
	}
	if h.adminKey != "" && subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) == 1 {
		target, ok := resolve()
		if !ok {
			return nil, "", false
		}
		if actor == "" {
			actor = "operator"
		}
		return target, "admin:" + actor, true
	}
	header := c.GetHeader("Authorization")
	if strings.HasPrefix(header, "Bearer ") && h.auth != nil {
		callerID, ok := h.auth.ParseToken(strings.TrimPrefix(header, "Bearer "))
		if !ok || callerID <= 0 {
			h.configFail(c, http.StatusUnauthorized, "登录态无效")
			return nil, "", false
		}
		target, ok := resolve()
		if !ok {
			return nil, "", false
		}
		ancestor, err := h.isStrictAncestor(c, callerID, target.MemberID)
		if err != nil {
			h.configFail(c, http.StatusInternalServerError, "账户链查询失败")
			return nil, "", false
		}
		if !ancestor {
			h.configFail(c, http.StatusForbidden, "越权：只能配置直属下线子孙账户")
			return nil, "", false
		}
		return target, fmt.Sprintf("agent:%d", callerID), true
	}
	h.configFail(c, http.StatusUnauthorized, "缺少管理令牌或代理登录态")
	return nil, "", false
}

// resolveTargetAccount 解析过渡期账户引用。member_id 命中时仍以账号名做一致性校验；
// member_id 未命中时按原始账号或自定义账号兜底，避免 sim/Go ID 不一致导致写穿失败。
func (h *ConfigWriteHandler) resolveTargetAccount(c *gin.Context, memberID int64, accountName string) (*accountMoneyRow, error) {
	var byID *accountMoneyRow
	if memberID > 0 {
		row, err := loadTargetAccount(h.db.WithContext(c), memberID)
		if err != nil {
			return nil, err
		}
		byID = row
	}
	var byName *accountMoneyRow
	name := strings.TrimSpace(accountName)
	if name != "" {
		var row accountMoneyRow
		err := h.db.WithContext(c).
			Where("lower(account) = lower(?) OR (custom_account <> '' AND lower(custom_account) = lower(?))", name, name).
			First(&row).Error
		if err != nil && !errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, err
		}
		if err == nil {
			byName = &row
		}
	}
	if byID != nil && byName != nil && byID.MemberID != byName.MemberID {
		return nil, fmt.Errorf("member_id 与账号指向不一致")
	}
	if byID != nil {
		return byID, nil
	}
	return byName, nil
}

// isStrictAncestor 沿 parent_id 上溯判定 ancestor 是否为 target 的严格祖先（不含自身）。环路/断链安全退出。
func (h *ConfigWriteHandler) isStrictAncestor(c *gin.Context, ancestorID, targetID int64) (bool, error) {
	current := targetID
	seen := map[int64]bool{}
	for depth := 0; depth < 16; depth++ {
		var row struct {
			ParentID int64 `gorm:"column:parent_id"`
		}
		err := h.db.WithContext(c).Table("accounts").Select("parent_id").Where("member_id = ?", current).Scan(&row).Error
		if err != nil {
			return false, err
		}
		if row.ParentID == ancestorID {
			return true, nil
		}
		if row.ParentID == 0 || seen[row.ParentID] {
			return false, nil
		}
		seen[row.ParentID] = true
		current = row.ParentID
	}
	return false, nil
}

// loadTargetAccount 校验目标账户存在且层级可配置（2-11：一级代理至会员）。
func loadTargetAccount(tx *gorm.DB, memberID int64) (*accountMoneyRow, error) {
	var row accountMoneyRow
	err := tx.Where("member_id = ?", memberID).First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

// gameKnown 游戏必须已配置（game_settings 九游戏注册表）。
func gameKnown(tx *gorm.DB, gameID int) (bool, error) {
	var count int64
	if err := tx.Table("game_settings").Where("game_id = ?", gameID).Count(&count).Error; err != nil {
		return false, err
	}
	return count > 0, nil
}

func exactScale(v decimal.Decimal, places int32) bool {
	return v.Round(places).Equal(v)
}

// capExceeded 上限语义：parentCap>0 时 child 为 0（不限）或超过 cap 均属越界；parentCap=0（不限）不约束。
func capExceeded(childVal, parentCap decimal.Decimal) bool {
	if !parentCap.IsPositive() {
		return false
	}
	return !childVal.IsPositive() || childVal.GreaterThan(parentCap)
}

type limitWaterWaterItem struct {
	HandicapID int             `json:"handicapId"`
	WaterRate  decimal.Decimal `json:"waterRate"`
}

type limitWaterItem struct {
	SettingMarketID int                   `json:"settingMarketId"`
	OneBetMin       decimal.Decimal       `json:"oneBetMin"`
	OneBetMax       decimal.Decimal       `json:"oneBetMax"`
	OneItemMax      decimal.Decimal       `json:"oneItemMax"`
	Water           []limitWaterWaterItem `json:"water"`
}

type limitWaterRequest struct {
	Plate    *plateChange     `json:"plate"`
	MemberID int64            `json:"memberId"`
	Account  string           `json:"account"`
	GameID   int              `json:"gameId"`
	Actor    string           `json:"actor"`
	Items    []limitWaterItem `json:"items"`
}

// UpsertLimitWater POST /api/manage/member/limit-water。
// 单事务写入 account_bet_limit（按玩法）+ account_water（盘口逐格）；写库后下一次下注即时生效。
func (h *ConfigWriteHandler) UpsertLimitWater(c *gin.Context) {
	var body limitWaterRequest
	if err := c.ShouldBindJSON(&body); err != nil {
		h.configFail(c, http.StatusBadRequest, "退水限额参数错误")
		return
	}
	if (body.MemberID <= 0 && strings.TrimSpace(body.Account) == "") || body.GameID <= 0 || len(body.Items) == 0 || len(body.Items) > 100 {
		h.configFail(c, http.StatusBadRequest, "退水限额参数错误")
		return
	}
	for i := range body.Items {
		item := &body.Items[i]
		if item.SettingMarketID <= 0 || len(item.Water) == 0 || len(item.Water) > 9 {
			h.configFail(c, http.StatusBadRequest, "退水限额参数错误：玩法或水格缺失")
			return
		}
		if item.OneBetMin.IsNegative() || item.OneBetMax.IsNegative() || item.OneItemMax.IsNegative() {
			h.configFail(c, http.StatusBadRequest, "限额不能为负")
			return
		}
		if !exactScale(item.OneBetMin, 2) || !exactScale(item.OneBetMax, 2) || !exactScale(item.OneItemMax, 2) {
			h.configFail(c, http.StatusBadRequest, "限额最多两位小数")
			return
		}
		if item.OneBetMin.IsPositive() && item.OneBetMax.IsPositive() && item.OneBetMin.GreaterThan(item.OneBetMax) {
			h.configFail(c, http.StatusBadRequest, "单注下限不能高于单注上限")
			return
		}
		for _, w := range item.Water {
			if w.HandicapID < 1 || w.HandicapID > 9 {
				h.configFail(c, http.StatusBadRequest, "盘口编号须在 1-9")
				return
			}
			if w.WaterRate.IsNegative() {
				h.configFail(c, http.StatusBadRequest, "退水率不能为负")
				return
			}
			if !exactScale(w.WaterRate, 4) {
				h.configFail(c, http.StatusBadRequest, "退水率最多四位小数")
				return
			}
		}
	}
	resolvedTarget, actor, ok := h.authorizeTarget(c, body.MemberID, body.Account, body.Actor)
	if !ok {
		return
	}
	var result *plateResult
	err := h.db.WithContext(c).Transaction(func(tx *gorm.DB) error {
		target, err := loadTargetAccount(tx.Clauses(clause.Locking{Strength: "UPDATE"}), resolvedTarget.MemberID)
		if err != nil {
			return err
		}
		if target == nil {
			return fmt.Errorf("目标账户不存在")
		}
		if target.MemberLevel < 2 || target.MemberLevel > 11 {
			return fmt.Errorf("目标账户层级不可配置")
		}
		var hash string
		if body.Plate != nil {
			result, hash, err = body.beginPlate(tx, target, actor)
			if err != nil || result != nil {
				return err
			}
		} else if target.PlatePending {
			return fmt.Errorf("盘口同步：等待确认")
		}
		seen := map[int]bool{}
		known, err := gameKnown(tx, body.GameID)
		if err != nil {
			return err
		}
		if !known {
			return fmt.Errorf("游戏未配置")
		}
		for i := range body.Items {
			item := &body.Items[i]
			// 玩法组必须存在于矩阵；基准行（A 盘 handicap=1）同时承担限额默认上限。
			base, err := loadMatrixRow(tx, body.GameID, item.SettingMarketID, 1)
			if err != nil {
				return err
			}
			if base == nil {
				return fmt.Errorf("玩法组 %d 无赔率矩阵", item.SettingMarketID)
			}
			// 整盘契约：提交的退水格集合必须恰好覆盖该玩法矩阵全部盘口格。
			// 缺格时 sim 侧读回退首格而 Go 按格精确读取，两侧会产生静默分歧（owner-review-1 缺陷）；
			// 显式拒绝使部分提交不可能成功。
			var matrixHandicaps []int
			if err := tx.Model(&OddsMatrix{}).Where("game_id = ? AND setting_market_id = ?", body.GameID, item.SettingMarketID).
				Pluck("handicap_id", &matrixHandicaps).Error; err != nil {
				return err
			}
			if body.Plate != nil {
				if seen[item.SettingMarketID] || len(matrixHandicaps) != 9 {
					return fmt.Errorf("盘口同步：重复玩法或矩阵不完整")
				}
				seen[item.SettingMarketID] = true
				if err := mergePlateCells(tx, target.MemberID, body.GameID, body.Plate.Handicap, item); err != nil {
					return err
				}
			}
			submitted := map[int]bool{}
			for _, w := range item.Water {
				submitted[w.HandicapID] = true
			}
			if len(submitted) != len(matrixHandicaps) {
				return fmt.Errorf("玩法 %d 退水须整盘提交：矩阵 %d 格实收 %d 格", item.SettingMarketID, len(matrixHandicaps), len(submitted))
			}
			for _, mh := range matrixHandicaps {
				if !submitted[mh] {
					return fmt.Errorf("玩法 %d 退水缺盘口 %d：须整盘提交", item.SettingMarketID, mh)
				}
			}
			// 限额约束：直接上级生效值（显式行优先、缺省矩阵默认）为上限；无上级（直属公司）退回矩阵默认。
			pMin, pMax, pItem, err := resolveBetLimit(tx, target.ParentID, body.GameID, item.SettingMarketID, base)
			if err != nil {
				return err
			}
			if item.OneBetMin.LessThan(pMin) {
				return fmt.Errorf("玩法 %d 单注下限低于上级下限 %s", item.SettingMarketID, pMin)
			}
			if capExceeded(item.OneBetMax, pMax) {
				return fmt.Errorf("玩法 %d 单注上限超过上级上限 %s", item.SettingMarketID, pMax)
			}
			if capExceeded(item.OneItemMax, pItem) {
				return fmt.Errorf("玩法 %d 单项上限超过上级上限 %s", item.SettingMarketID, pItem)
			}
			limitRow := AccountBetLimit{
				MemberID: target.MemberID, GameID: body.GameID, SettingMarketID: item.SettingMarketID,
				OneBetMin: item.OneBetMin, OneBetMax: item.OneBetMax, OneItemMax: item.OneItemMax,
			}
			if err := tx.Clauses(clause.OnConflict{
				Columns:   []clause.Column{{Name: "member_id"}, {Name: "game_id"}, {Name: "setting_market_id"}},
				DoUpdates: clause.AssignmentColumns([]string{"one_bet_min", "one_bet_max", "one_item_max", "updated_at"}),
			}).Create(&limitRow).Error; err != nil {
				return err
			}
			for _, w := range item.Water {
				cell, err := loadMatrixRow(tx, body.GameID, item.SettingMarketID, w.HandicapID)
				if err != nil {
					return err
				}
				if cell == nil {
					return fmt.Errorf("玩法 %d 盘口 %d 无赔率矩阵格", item.SettingMarketID, w.HandicapID)
				}
				// 退水约束：不超过直接上级同格生效退水（显式行优先、缺省该格满水）。
				pWater, err := resolveWaterRate(tx, target.ParentID, body.GameID, item.SettingMarketID, w.HandicapID, cell.FullWater)
				if err != nil {
					return err
				}
				if body.Plate != nil && (w.WaterRate.IsNegative() || w.WaterRate.GreaterThan(cell.FullWater)) {
					return fmt.Errorf("盘口同步：退水超出矩阵")
				}
				if w.WaterRate.GreaterThan(pWater) {
					return fmt.Errorf("玩法 %d 盘口 %d 退水率超过上级同格 %s", item.SettingMarketID, w.HandicapID, pWater)
				}
				waterRow := AccountWater{
					MemberID: target.MemberID, GameID: body.GameID,
					SettingMarketID: item.SettingMarketID, HandicapID: w.HandicapID, WaterRate: w.WaterRate,
				}
				conflict := clause.OnConflict{
					Columns:   []clause.Column{{Name: "member_id"}, {Name: "game_id"}, {Name: "setting_market_id"}, {Name: "handicap_id"}},
					DoUpdates: clause.AssignmentColumns([]string{"water_rate", "updated_at"}),
				}
				if body.Plate != nil && w.HandicapID != body.Plate.Handicap {
					// Existing hidden cells are read-only, including their update timestamps.
					conflict.DoUpdates = nil
					conflict.DoNothing = true
				}
				if err := tx.Clauses(conflict).Create(&waterRow).Error; err != nil {
					return err
				}
			}
		}
		if body.Plate != nil {
			result, err = body.finishPlate(tx, target, hash)
			return err
		}
		return nil
	})
	if err != nil {
		status := http.StatusInternalServerError
		msg := err.Error()
		if strings.HasPrefix(msg, "盘口同步") || strings.Contains(msg, "不存在") || strings.Contains(msg, "未配置") || strings.Contains(msg, "不可配置") ||
			strings.Contains(msg, "无赔率矩阵") || strings.Contains(msg, "低于上级") || strings.Contains(msg, "超过上级") ||
			strings.Contains(msg, "整盘") {
			status = http.StatusBadRequest
		}
		h.configFail(c, status, "写入失败："+msg)
		return
	}
	if result != nil {
		c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": result})
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{"memberId": resolvedTarget.MemberID, "gameId": body.GameID, "items": len(body.Items), "actor": actor}})
}

type holdItem struct {
	GameID            int             `json:"gameId"`
	ParentHoldRate    decimal.Decimal `json:"parentHoldRate"`
	InterceptHoldRate decimal.Decimal `json:"interceptHoldRate"`
	IsInterceptHold   bool            `json:"isInterceptHold"`
}

// UpsertParentHold POST /api/manage/member/hold。
// 占成按每个游戏单独设；account_parent_hold 生效时间制：每次写入追加新生效行（effective_from = 服务器当前时间），不改写历史。
func (h *ConfigWriteHandler) UpsertParentHold(c *gin.Context) {
	var body struct {
		MemberID int64      `json:"memberId"`
		Account  string     `json:"account"`
		Actor    string     `json:"actor"`
		Items    []holdItem `json:"items"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		h.configFail(c, http.StatusBadRequest, "占成参数错误")
		return
	}
	if (body.MemberID <= 0 && strings.TrimSpace(body.Account) == "") || len(body.Items) == 0 || len(body.Items) > 20 {
		h.configFail(c, http.StatusBadRequest, "占成参数错误")
		return
	}
	for _, item := range body.Items {
		if item.GameID <= 0 {
			h.configFail(c, http.StatusBadRequest, "占成参数错误：游戏缺失")
			return
		}
		if item.ParentHoldRate.IsNegative() || item.InterceptHoldRate.IsNegative() {
			h.configFail(c, http.StatusBadRequest, "占成率不能为负")
			return
		}
		if item.ParentHoldRate.GreaterThan(decimal.NewFromInt(100)) || item.InterceptHoldRate.GreaterThan(decimal.NewFromInt(100)) {
			h.configFail(c, http.StatusBadRequest, "占成率不能超过 100")
			return
		}
		if !exactScale(item.ParentHoldRate, 4) || !exactScale(item.InterceptHoldRate, 4) {
			h.configFail(c, http.StatusBadRequest, "占成率最多四位小数")
			return
		}
	}
	resolvedTarget, actor, ok := h.authorizeTarget(c, body.MemberID, body.Account, body.Actor)
	if !ok {
		return
	}
	now := h.now()
	err := h.db.WithContext(c).Transaction(func(tx *gorm.DB) error {
		target, err := loadTargetAccount(tx, resolvedTarget.MemberID)
		if err != nil {
			return err
		}
		if target == nil {
			return fmt.Errorf("目标账户不存在")
		}
		if target.MemberLevel < 3 || target.MemberLevel > 11 {
			return fmt.Errorf("占成对象须有上级代理")
		}
		seenGames := map[int]bool{}
		for _, item := range body.Items {
			if seenGames[item.GameID] {
				return fmt.Errorf("游戏 %d 重复", item.GameID)
			}
			seenGames[item.GameID] = true
			known, err := gameKnown(tx, item.GameID)
			if err != nil {
				return err
			}
			if !known {
				return fmt.Errorf("游戏 %d 未配置", item.GameID)
			}
			row := AccountParentHold{
				ChildMemberID: target.MemberID, GameID: item.GameID,
				ParentHoldRate: item.ParentHoldRate, InterceptHoldRate: item.InterceptHoldRate,
				IsInterceptHold: item.IsInterceptHold, EffectiveFrom: now,
			}
			if err := tx.Create(&row).Error; err != nil {
				return err
			}
		}
		return nil
	})
	if err != nil {
		status := http.StatusInternalServerError
		msg := err.Error()
		if strings.Contains(msg, "不存在") || strings.Contains(msg, "未配置") || strings.Contains(msg, "须有上级") ||
			strings.Contains(msg, "重复") {
			status = http.StatusBadRequest
		}
		h.configFail(c, status, "写入失败："+msg)
		return
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{"memberId": resolvedTarget.MemberID, "items": len(body.Items), "effectiveFrom": now.UTC().Format(time.RFC3339), "actor": actor}})
}

func (h *ConfigWriteHandler) RegisterRoutes(r *gin.Engine) {
	r.POST("/api/manage/member/limit-water", h.UpsertLimitWater)
	r.POST("/api/manage/member/hold", h.UpsertParentHold)
}
