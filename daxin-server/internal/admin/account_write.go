package admin

import (
	"crypto/subtle"
	"database/sql"
	"errors"
	"fmt"
	"net/http"
	"sort"
	"strconv"
	"strings"
	"time"

	"daxin-server/internal/auth"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"golang.org/x/crypto/bcrypt"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// AccountWriteHandler 是账户树写入口。它面向内部 sim/管理端写穿，不模拟真实站 HTTP 形状；
// 关键目标是所有账户资金和余额流水在 PostgreSQL 单事务内一致落库。
type AccountWriteHandler struct {
	db         *gorm.DB
	adminToken string
	auth       *auth.Handler
}

func NewAccountWriteHandler(db *gorm.DB, adminToken string, authHandler *auth.Handler) *AccountWriteHandler {
	return &AccountWriteHandler{db: db, adminToken: adminToken, auth: authHandler}
}

func (h *AccountWriteHandler) RegisterRoutes(r gin.IRouter) {
	r.POST("/api/manage/account/create", h.Create)
	r.POST("/api/manage/account/update", h.Update)
	r.POST("/api/manage/account/credit-setting", h.CreditSetting)
	r.POST("/api/manage/account/status", h.Status)
	r.POST("/api/manage/account/save-draw-balances", h.SaveDrawBalances)
	r.POST("/api/manage/account/save-draw", h.SaveDraw)
	r.POST("/api/manage/account/recycle", h.Recycle)
}

type accountWriteRow struct {
	MemberID          int64           `gorm:"column:member_id;primaryKey"`
	Account           string          `gorm:"column:account"`
	CustomAccount     string          `gorm:"column:custom_account"`
	PasswordHash      string          `gorm:"column:password_hash"`
	Nickname          string          `gorm:"column:nickname"`
	Memo              string          `gorm:"column:memo"`
	ParentID          int64           `gorm:"column:parent_id"`
	ParentLevel       int             `gorm:"column:parent_level"`
	MemberLevel       int             `gorm:"column:member_level"`
	MoneyType         int16           `gorm:"column:money_type"`
	Balance           decimal.Decimal `gorm:"column:balance"`
	Credit            decimal.Decimal `gorm:"column:credit"`
	TotalHoldRate     decimal.Decimal `gorm:"column:total_hold_rate"`
	IsDisabled        bool            `gorm:"column:is_disabled"`
	IsLocked          bool            `gorm:"column:is_locked"`
	IsPaused          bool            `gorm:"column:is_paused"`
	IsMultipleBet     bool            `gorm:"column:is_multiple_bet"`
	OverLevelSaveDraw bool            `gorm:"column:over_level_save_draw"`
	HandicapID        int             `gorm:"column:handicap_id"`
}

func (accountWriteRow) TableName() string { return "accounts" }

type accountWriteLog struct {
	MemberID     int64           `gorm:"column:member_id"`
	ChangeType   string          `gorm:"column:change_type"`
	Amount       decimal.Decimal `gorm:"column:amount"`
	BalanceAfter decimal.Decimal `gorm:"column:balance_after"`
	RefID        string          `gorm:"column:ref_id"`
	Remark       string          `gorm:"column:remark"`
}

func (accountWriteLog) TableName() string { return "balance_logs" }

type accountWriteActor struct {
	admin    bool
	memberID int64
	level    int
}

var (
	errAccountWriteTargetMissing = errors.New("目标账户不存在")
	errAccountWriteRefConflict   = errors.New("member_id 与账号名指向不同账户")
	errAccountWriteForbidden     = errors.New("无权操作目标账户")
)

func writeFail(c *gin.Context, status int, message string) {
	c.JSON(status, gin.H{"Data": message, "Status": 2})
}

func accountWriteOK(c *gin.Context, data gin.H) {
	c.JSON(http.StatusOK, gin.H{"Data": data, "Status": 1})
}

func firstPositiveInt64(values ...int64) int64 {
	for _, v := range values {
		if v > 0 {
			return v
		}
	}
	return 0
}

func firstNonEmpty(values ...string) string {
	for _, v := range values {
		if strings.TrimSpace(v) != "" {
			return strings.TrimSpace(v)
		}
	}
	return ""
}

func (h *AccountWriteHandler) authenticate(c *gin.Context) (accountWriteActor, bool) {
	if h.adminToken != "" && subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminToken)) == 1 {
		return accountWriteActor{admin: true}, true
	}
	if h.auth == nil {
		return accountWriteActor{}, false
	}
	header := strings.TrimSpace(c.GetHeader("Authorization"))
	if !strings.HasPrefix(strings.ToLower(header), "bearer ") {
		return accountWriteActor{}, false
	}
	memberID, ok := h.auth.ParseToken(strings.TrimSpace(header[7:]))
	if !ok {
		return accountWriteActor{}, false
	}
	var actor accountWriteRow
	if err := h.db.Where("member_id = ?", memberID).First(&actor).Error; err != nil {
		return accountWriteActor{}, false
	}
	if actor.IsDisabled || actor.MemberLevel < 2 || actor.MemberLevel > 10 {
		return accountWriteActor{}, false
	}
	return accountWriteActor{memberID: actor.MemberID, level: actor.MemberLevel}, true
}

func lookupAccountByID(tx *gorm.DB, memberID int64) (*accountWriteRow, error) {
	var row accountWriteRow
	err := tx.Where("member_id = ?", memberID).First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

func lookupAccountsByName(tx *gorm.DB, name string) ([]accountWriteRow, error) {
	var rows []accountWriteRow
	if strings.TrimSpace(name) == "" {
		return rows, nil
	}
	err := tx.Where("lower(account) = lower(?) OR (custom_account <> '' AND lower(custom_account) = lower(?))", name, name).
		Order("member_id").Limit(2).Find(&rows).Error
	return rows, err
}

// resolveAccountRef 与配置写穿同口径：member_id 优先，账号/别名不区分大小写兜底；
// 两个引用同时命中不同账户必须拒绝，不能静默写错人。
func resolveAccountRef(tx *gorm.DB, memberID int64, accountName string) (*accountWriteRow, error) {
	var byID *accountWriteRow
	var err error
	if memberID > 0 {
		byID, err = lookupAccountByID(tx, memberID)
		if err != nil {
			return nil, err
		}
	}
	var byName *accountWriteRow
	if accountName != "" {
		matches, err := lookupAccountsByName(tx, accountName)
		if err != nil {
			return nil, err
		}
		if len(matches) > 1 {
			return nil, fmt.Errorf("账号名匹配不唯一")
		}
		if len(matches) == 1 {
			copyRow := matches[0]
			byName = &copyRow
		}
	}
	switch {
	case byID != nil && byName != nil && byID.MemberID != byName.MemberID:
		return nil, errAccountWriteRefConflict
	case byID != nil:
		return byID, nil
	case byName != nil:
		return byName, nil
	default:
		return nil, errAccountWriteTargetMissing
	}
}

func strictAncestor(tx *gorm.DB, targetParentID int64, actorID int64) (bool, error) {
	current := targetParentID
	for depth := 0; current != 0 && depth < 16; depth++ {
		if current == actorID {
			return true, nil
		}
		var parentID int64
		if err := tx.Table("accounts").Where("member_id = ?", current).Pluck("parent_id", &parentID).Error; err != nil {
			return false, err
		}
		if parentID == current {
			return false, nil
		}
		current = parentID
	}
	return false, nil
}

func (h *AccountWriteHandler) authorizeCreate(tx *gorm.DB, actor accountWriteActor, parent *accountWriteRow) error {
	if actor.admin {
		return nil
	}
	if parent == nil {
		return errAccountWriteForbidden
	}
	if actor.memberID == parent.MemberID {
		return nil
	}
	ok, err := strictAncestor(tx, parent.ParentID, actor.memberID)
	if err != nil {
		return err
	}
	if !ok {
		return errAccountWriteForbidden
	}
	return nil
}

func (h *AccountWriteHandler) authorizeTarget(tx *gorm.DB, actor accountWriteActor, target *accountWriteRow) error {
	if actor.admin {
		return nil
	}
	ok, err := strictAncestor(tx, target.ParentID, actor.memberID)
	if err != nil {
		return err
	}
	if !ok {
		return errAccountWriteForbidden
	}
	return nil
}

func lockAccount(tx *gorm.DB, memberID int64) (*accountWriteRow, error) {
	var row accountWriteRow
	err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).Where("member_id = ?", memberID).First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, errAccountWriteTargetMissing
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

func insertBalanceLog(tx *gorm.DB, memberID int64, changeType string, amount, balanceAfter decimal.Decimal, refID, remark string) error {
	return tx.Create(&accountWriteLog{
		MemberID: memberID, ChangeType: changeType, Amount: amount,
		BalanceAfter: balanceAfter, RefID: refID, Remark: remark,
	}).Error
}

func lockAccountsOrdered(tx *gorm.DB, ids ...int64) (map[int64]*accountWriteRow, error) {
	unique := map[int64]bool{}
	ordered := make([]int64, 0, len(ids))
	for _, id := range ids {
		if id > 0 && !unique[id] {
			unique[id] = true
			ordered = append(ordered, id)
		}
	}
	sort.Slice(ordered, func(i, j int) bool { return ordered[i] < ordered[j] })
	rows := make(map[int64]*accountWriteRow, len(ordered))
	for _, id := range ordered {
		row, err := lockAccount(tx, id)
		if err != nil {
			return nil, err
		}
		rows[id] = row
	}
	return rows, nil
}

func updateAccountBalance(tx *gorm.DB, memberID int64, balance decimal.Decimal) error {
	return tx.Model(&accountWriteRow{}).Where("member_id = ?", memberID).
		Updates(map[string]any{"balance": balance, "updated_at": time.Now()}).Error
}

func loadLineTotalRate(tx *gorm.DB, row *accountWriteRow) (decimal.Decimal, error) {
	var rate decimal.Decimal
	err := tx.Table("account_hold_line").Where("member_id = ? AND balance_group = 1", row.MemberID).
		Pluck("total_hold_rate", &rate).Error
	if err == nil && !rate.IsZero() {
		return rate, nil
	}
	if err != nil && !errors.Is(err, gorm.ErrRecordNotFound) {
		return decimal.Zero, err
	}
	return row.TotalHoldRate, nil
}

func validPercent(rate decimal.Decimal) bool {
	return !rate.IsNegative() && rate.LessThanOrEqual(decimal.NewFromInt(100)) && rate.Equal(rate.Round(4))
}

func validMoneyAmount(amount decimal.Decimal) bool {
	return !amount.IsNegative() && amount.Equal(amount.Round(6))
}

func accountRefID(memberID int64) string { return "account:" + strconv.FormatInt(memberID, 10) }

type accountHoldInput struct {
	GameID            int             `json:"gameId"`
	ParentHoldRate    decimal.Decimal `json:"parentHoldRate"`
	InterceptHoldRate decimal.Decimal `json:"interceptHoldRate"`
	IsInterceptHold   bool            `json:"isInterceptHold"`
}

type createAccountRequest struct {
	Account             string             `json:"account"`
	Password            string             `json:"password"`
	Nickname            string             `json:"nickname"`
	Memo                string             `json:"memo"`
	ParentMemberID      int64              `json:"parentMemberId"`
	ParentMemberIDSnake int64              `json:"parent_member_id"`
	ParentAccount       string             `json:"parentAccount"`
	ParentAccountSnake  string             `json:"parent_account"`
	MemberLevel         int                `json:"memberLevel"`
	MemberLevelSnake    int                `json:"member_level"`
	MoneyType           int16              `json:"moneyType"`
	MoneyTypeSnake      int16              `json:"money_type"`
	Credit              decimal.Decimal    `json:"credit"`
	Amount              decimal.Decimal    `json:"amount"`
	TotalHoldRate       decimal.Decimal    `json:"totalHoldRate"`
	TotalHoldRateSnake  decimal.Decimal    `json:"total_hold_rate"`
	HandicapID          int                `json:"handicapId"`
	HandicapIDSnake     int                `json:"handicap_id"`
	IsMultipleBet       bool               `json:"isMultipleBet"`
	IsMultipleBetSnake  bool               `json:"is_multiple_bet"`
	OverLevelSaveDraw   bool               `json:"overLevelSaveDraw"`
	OverLevelSaveSnake  bool               `json:"over_level_save_draw"`
	Holds               []accountHoldInput `json:"holds"`
	Actor               string             `json:"actor"`
}

func (r createAccountRequest) normalized() createAccountRequest {
	r.ParentMemberID = firstPositiveInt64(r.ParentMemberID, r.ParentMemberIDSnake)
	r.ParentAccount = firstNonEmpty(r.ParentAccount, r.ParentAccountSnake)
	if r.MemberLevel == 0 {
		r.MemberLevel = r.MemberLevelSnake
	}
	if r.MoneyType == 0 {
		r.MoneyType = r.MoneyTypeSnake
	}
	if r.Credit.IsZero() && !r.Amount.IsZero() {
		r.Credit = r.Amount
	}
	if r.TotalHoldRate.IsZero() && !r.TotalHoldRateSnake.IsZero() {
		r.TotalHoldRate = r.TotalHoldRateSnake
	}
	if r.HandicapID == 0 {
		r.HandicapID = r.HandicapIDSnake
	}
	if !r.IsMultipleBet {
		r.IsMultipleBet = r.IsMultipleBetSnake
	}
	if !r.OverLevelSaveDraw {
		r.OverLevelSaveDraw = r.OverLevelSaveSnake
	}
	r.Account = strings.TrimSpace(r.Account)
	r.Nickname = strings.TrimSpace(r.Nickname)
	r.Memo = strings.TrimSpace(r.Memo)
	return r
}

func (h *AccountWriteHandler) Create(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req createAccountRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req = req.normalized()
	if req.Account == "" || len([]rune(req.Account)) > 12 || req.Password == "" {
		writeFail(c, http.StatusBadRequest, "账号或密码参数错误")
		return
	}
	if req.MemberLevel < 2 || req.MemberLevel > 11 || (req.MoneyType != 1 && req.MoneyType != 2) {
		writeFail(c, http.StatusBadRequest, "层级或资金模式错误")
		return
	}
	if !validMoneyAmount(req.Credit) || !validPercent(req.TotalHoldRate) {
		writeFail(c, http.StatusBadRequest, "额度或占成参数错误")
		return
	}
	seenHoldGames := map[int]bool{}
	for _, hold := range req.Holds {
		if hold.GameID <= 0 || !validPercent(hold.ParentHoldRate) || !validPercent(hold.InterceptHoldRate) || seenHoldGames[hold.GameID] {
			writeFail(c, http.StatusBadRequest, "占成参数错误")
			return
		}
		seenHoldGames[hold.GameID] = true
	}
	if req.HandicapID == 0 {
		req.HandicapID = 1
	}
	if req.HandicapID < 1 || req.HandicapID > 9 {
		writeFail(c, http.StatusBadRequest, "盘口参数错误")
		return
	}

	passwordHash, err := bcrypt.GenerateFromPassword([]byte(req.Password), bcrypt.DefaultCost)
	if err != nil {
		writeFail(c, http.StatusInternalServerError, "密码处理失败")
		return
	}
	var createdID int64
	err = h.db.Transaction(func(tx *gorm.DB) error {
		var parent *accountWriteRow
		if req.MemberLevel > 2 {
			resolved, err := resolveAccountRef(tx, req.ParentMemberID, req.ParentAccount)
			if err != nil {
				return err
			}
			parent = resolved
			if parent.MemberLevel < 2 || parent.MemberLevel >= req.MemberLevel {
				return fmt.Errorf("上级层级错误")
			}
			if parent.IsDisabled {
				return fmt.Errorf("上级账号已停用")
			}
		} else if req.ParentMemberID != 0 || req.ParentAccount != "" {
			return fmt.Errorf("一级代理不能有上级账户")
		}
		if err := h.authorizeCreate(tx, actor, parent); err != nil {
			return err
		}
		if parent != nil && req.MemberLevel < 11 {
			parentTotal, err := loadLineTotalRate(tx, parent)
			if err != nil {
				return err
			}
			if req.TotalHoldRate.GreaterThan(parentTotal) {
				return fmt.Errorf("占成不能超过上级")
			}
		}
		matches, err := lookupAccountsByName(tx, req.Account)
		if err != nil {
			return err
		}
		if len(matches) > 0 {
			return fmt.Errorf("账号已存在")
		}

		if parent != nil {
			lockedParent, err := lockAccount(tx, parent.MemberID)
			if err != nil {
				return err
			}
			parent = lockedParent
			if req.Credit.GreaterThan(parent.Balance) {
				return fmt.Errorf("下级额度不能超过上级剩余额度")
			}
		}

		initialBalance := req.Credit
		err = tx.Raw(`INSERT INTO accounts
			(account,password_hash,nickname,memo,parent_id,parent_level,member_level,money_type,balance,credit,total_hold_rate,handicap_id,is_multiple_bet,over_level_save_draw)
			VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING member_id`,
			req.Account, string(passwordHash), req.Nickname, req.Memo,
			parentIDOrZero(parent), parentLevelOrZero(parent), req.MemberLevel, req.MoneyType,
			initialBalance, req.Credit, req.TotalHoldRate, req.HandicapID, req.IsMultipleBet, req.OverLevelSaveDraw).
			Scan(&createdID).Error
		if err != nil {
			return err
		}
		if createdID == 0 {
			return fmt.Errorf("账户创建失败")
		}
		if !req.TotalHoldRate.IsZero() && req.MemberLevel < 11 {
			if err := tx.Exec(`INSERT INTO account_hold_line (member_id,balance_group,total_hold_rate) VALUES (?,1,?)
				ON CONFLICT (member_id,balance_group) DO UPDATE SET total_hold_rate=EXCLUDED.total_hold_rate,updated_at=now()`,
				createdID, req.TotalHoldRate).Error; err != nil {
				return err
			}
		}
		for _, hold := range req.Holds {
			var known int64
			if err := tx.Table("game_settings").Where("game_id = ?", hold.GameID).Count(&known).Error; err != nil {
				return err
			}
			if known == 0 {
				return fmt.Errorf("游戏 %d 未配置", hold.GameID)
			}
			if err := tx.Exec(`INSERT INTO account_parent_hold (child_member_id,game_id,parent_hold_rate,intercept_hold_rate,is_intercept_hold,effective_from)
				VALUES (?,?,?,?,?,now())`, createdID, hold.GameID, hold.ParentHoldRate, hold.InterceptHoldRate, hold.IsInterceptHold).Error; err != nil {
				return err
			}
		}
		if parent != nil && !req.Credit.IsZero() {
			parent.Balance = parent.Balance.Sub(req.Credit)
			if err := updateAccountBalance(tx, parent.MemberID, parent.Balance); err != nil {
				return err
			}
			if err := insertBalanceLog(tx, parent.MemberID, "credit_assign", req.Credit.Neg(), parent.Balance, accountRefID(createdID), "开户划拨信用额度"); err != nil {
				return err
			}
		}
		if !initialBalance.IsZero() {
			if err := insertBalanceLog(tx, createdID, "account_opening", initialBalance, initialBalance, accountRefID(createdID), "开户初始额度"); err != nil {
				return err
			}
		}
		return nil
	})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	var created accountWriteRow
	if err := h.db.Where("member_id = ?", createdID).First(&created).Error; err != nil {
		writeAccountError(c, err)
		return
	}
	accountWriteOK(c, gin.H{
		"memberId": created.MemberID, "account": created.Account,
		"parentMemberId": created.ParentID, "balance": created.Balance, "credit": created.Credit,
	})
}

func parentIDOrZero(parent *accountWriteRow) int64 {
	if parent == nil {
		return 0
	}
	return parent.MemberID
}

func parentLevelOrZero(parent *accountWriteRow) int {
	if parent == nil {
		return 0
	}
	return parent.MemberLevel
}

type updateAccountRequest struct {
	MemberID           int64              `json:"memberId"`
	MemberIDSnake      int64              `json:"member_id"`
	Account            string             `json:"account"`
	Nickname           *string            `json:"nickname"`
	Memo               *string            `json:"memo"`
	Credit             *decimal.Decimal   `json:"credit"`
	Amount             *decimal.Decimal   `json:"amount"`
	NextDayEnabled     *bool              `json:"nextDayEnabled"`
	NextDayAmount      *decimal.Decimal   `json:"nextDayAmount"`
	Password           string             `json:"password"`
	IsMultipleBet      *bool              `json:"isMultipleBet"`
	IsMultipleBetSnake *bool              `json:"is_multiple_bet"`
	OverLevelSaveDraw  *bool              `json:"overLevelSaveDraw"`
	OverLevelSaveSnake *bool              `json:"over_level_save_draw"`
	Holds              []accountHoldInput `json:"holds"`
	Actor              string             `json:"actor"`
}

func (r *updateAccountRequest) normalized() {
	r.MemberID = firstPositiveInt64(r.MemberID, r.MemberIDSnake)
	r.Account = strings.TrimSpace(r.Account)
	if r.Credit == nil {
		r.Credit = r.Amount
	}
	if r.IsMultipleBet == nil {
		r.IsMultipleBet = r.IsMultipleBetSnake
	}
	if r.OverLevelSaveDraw == nil {
		r.OverLevelSaveDraw = r.OverLevelSaveSnake
	}
}

func (h *AccountWriteHandler) CreditSetting(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req struct {
		MemberID int64  `json:"memberId"`
		Account  string `json:"account"`
	}
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	target, err := resolveAccountRef(h.db, req.MemberID, strings.TrimSpace(req.Account))
	if err == nil {
		err = h.authorizeTarget(h.db, actor, target)
	}
	if err != nil {
		writeAccountError(c, err)
		return
	}
	if target.MoneyType != 1 || target.MemberLevel != 11 {
		writeFail(c, http.StatusBadRequest, "仅信用会员支持次日额度")
		return
	}
	var pending struct {
		NextDayEnabled bool
		NextDayAmount  decimal.Decimal
	}
	if err := h.db.Table("account_credit").Select("next_day_enabled, next_day_amount").
		Where("member_id = ? AND balance_group = 1", target.MemberID).Scan(&pending).Error; err != nil {
		writeFail(c, http.StatusInternalServerError, "无法读取次日信用额度")
		return
	}
	var amount any
	if pending.NextDayEnabled {
		amount = pending.NextDayAmount
	}
	accountWriteOK(c, gin.H{
		"nextDayEnabled": pending.NextDayEnabled, "nextDayAmount": amount,
		"credit": target.Credit, "balance": target.Balance,
	})
}

func saveNextDayCredit(tx *gorm.DB, target *accountWriteRow, req updateAccountRequest) error {
	if target.MoneyType != 1 || target.MemberLevel != 11 {
		return fmt.Errorf("仅信用会员支持次日额度")
	}
	credit := target.Credit
	if req.Credit != nil {
		credit = *req.Credit
	}
	amount := decimal.Zero
	if *req.NextDayEnabled {
		used := target.Credit.Sub(target.Balance)
		if req.NextDayAmount == nil || req.NextDayAmount.IsNegative() ||
			!req.NextDayAmount.IsInteger() || req.NextDayAmount.GreaterThanOrEqual(decimal.NewFromInt(1_000_000_000_000)) ||
			req.NextDayAmount.GreaterThanOrEqual(credit) || req.NextDayAmount.LessThan(used) {
			return fmt.Errorf("次日信用额度须为整数、不低于已用额度且小于当前信用额度")
		}
		amount = *req.NextDayAmount
	}
	// Only stage the configuration; accounts and the balance ledger remain authoritative.
	if err := tx.Exec(`INSERT INTO account_credit (member_id, balance_group, amount, balance, next_day_enabled, next_day_amount, updated_at)
		VALUES (?, 1, ?, ?, ?, ?, clock_timestamp())
		ON CONFLICT (member_id, balance_group) DO UPDATE SET
			next_day_enabled = EXCLUDED.next_day_enabled, next_day_amount = EXCLUDED.next_day_amount, updated_at = EXCLUDED.updated_at`,
		target.MemberID, target.Credit, target.Balance, *req.NextDayEnabled, amount).Error; err != nil {
		return fmt.Errorf("无法保存次日信用额度")
	}
	return nil
}

func (h *AccountWriteHandler) Update(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req updateAccountRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req.normalized()
	if req.MemberID == 0 && req.Account == "" {
		writeFail(c, http.StatusBadRequest, "缺少目标账户")
		return
	}
	if req.Credit != nil && !validMoneyAmount(*req.Credit) {
		writeFail(c, http.StatusBadRequest, "额度参数错误")
		return
	}
	if req.NextDayEnabled == nil && req.NextDayAmount != nil {
		writeFail(c, http.StatusBadRequest, "缺少次日额度开关")
		return
	}
	seenHoldGames := map[int]bool{}
	for _, hold := range req.Holds {
		if hold.GameID <= 0 || !validPercent(hold.ParentHoldRate) || !validPercent(hold.InterceptHoldRate) || seenHoldGames[hold.GameID] {
			writeFail(c, http.StatusBadRequest, "占成参数错误")
			return
		}
		seenHoldGames[hold.GameID] = true
	}

	var creditChanged bool
	err := h.db.Transaction(func(tx *gorm.DB) error {
		targetRef, err := resolveAccountRef(tx, req.MemberID, req.Account)
		if err != nil {
			return err
		}
		if err := h.authorizeTarget(tx, actor, targetRef); err != nil {
			return err
		}
		lockIDs := []int64{targetRef.MemberID}
		if targetRef.ParentID != 0 {
			lockIDs = append(lockIDs, targetRef.ParentID)
		}
		locked, err := lockAccountsOrdered(tx, lockIDs...)
		if err != nil {
			return err
		}
		target := locked[targetRef.MemberID]
		if req.NextDayEnabled != nil {
			if err := saveNextDayCredit(tx, target, req); err != nil {
				return err
			}
		}
		var parent *accountWriteRow
		if target.ParentID != 0 {
			parent = locked[target.ParentID]
		}
		updates := map[string]any{"updated_at": time.Now()}
		if req.Nickname != nil {
			updates["nickname"] = strings.TrimSpace(*req.Nickname)
		}
		if req.Memo != nil {
			updates["memo"] = strings.TrimSpace(*req.Memo)
		}
		if req.IsMultipleBet != nil {
			updates["is_multiple_bet"] = *req.IsMultipleBet
		}
		if req.OverLevelSaveDraw != nil {
			updates["over_level_save_draw"] = *req.OverLevelSaveDraw
		}
		if strings.TrimSpace(req.Password) != "" {
			hash, err := bcrypt.GenerateFromPassword([]byte(req.Password), bcrypt.DefaultCost)
			if err != nil {
				return fmt.Errorf("密码处理失败")
			}
			updates["password_hash"] = string(hash)
		}
		if req.Credit != nil && !req.Credit.Equal(target.Credit) {
			creditChanged = true
			newCredit := *req.Credit
			delta := newCredit.Sub(target.Credit)
			var childCredit decimal.Decimal
			if err := tx.Table("accounts").Where("parent_id = ?", target.MemberID).
				Select("COALESCE(SUM(credit),0)").Scan(&childCredit).Error; err != nil {
				return err
			}
			if newCredit.LessThan(childCredit) {
				return fmt.Errorf("额度不能低于已分配给下级的额度")
			}
			updates["credit"] = newCredit
			if target.MoneyType == 1 && !delta.IsZero() {
				if parent != nil && delta.IsPositive() && delta.GreaterThan(parent.Balance) {
					return fmt.Errorf("下级额度不能超过上级剩余额度")
				}
				target.Balance = target.Balance.Add(delta)
				updates["balance"] = target.Balance
				if err := insertBalanceLog(tx, target.MemberID, "credit_adjust", delta, target.Balance, accountRefID(target.MemberID), "信用额度调整"); err != nil {
					return err
				}
				if parent != nil {
					parent.Balance = parent.Balance.Sub(delta)
					if err := updateAccountBalance(tx, parent.MemberID, parent.Balance); err != nil {
						return err
					}
					if err := insertBalanceLog(tx, parent.MemberID, "credit_assign", delta.Neg(), parent.Balance, accountRefID(target.MemberID), "下级信用额度调整"); err != nil {
						return err
					}
				}
			}
			// MoneyType=2 现金模式：此处只改基本额度；钱包余额必须走存取款契约（F6 后续专项）。
		}
		for _, hold := range req.Holds {
			var known int64
			if err := tx.Table("game_settings").Where("game_id = ?", hold.GameID).Count(&known).Error; err != nil {
				return err
			}
			if known == 0 {
				return fmt.Errorf("游戏 %d 未配置", hold.GameID)
			}
			if err := tx.Exec(`INSERT INTO account_parent_hold (child_member_id,game_id,parent_hold_rate,intercept_hold_rate,is_intercept_hold,effective_from)
				VALUES (?,?,?,?,?,now())`, target.MemberID, hold.GameID, hold.ParentHoldRate, hold.InterceptHoldRate, hold.IsInterceptHold).Error; err != nil {
				return err
			}
		}
		if len(updates) == 1 {
			return nil
		}
		return tx.Model(&accountWriteRow{}).Where("member_id = ?", target.MemberID).Updates(updates).Error
	})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	target, err := resolveAccountRef(h.db, req.MemberID, req.Account)
	if err != nil {
		writeAccountError(c, err)
		return
	}
	data := gin.H{"memberId": target.MemberID, "account": target.Account, "balance": target.Balance, "credit": target.Credit}
	if req.NextDayEnabled != nil {
		data["nextDayEnabled"] = *req.NextDayEnabled
		data["creditChanged"] = creditChanged
	}
	accountWriteOK(c, data)
}

type statusAccountRequest struct {
	MemberID        int64  `json:"memberId"`
	MemberIDSnake   int64  `json:"member_id"`
	Account         string `json:"account"`
	IsDisabled      *bool  `json:"isDisabled"`
	IsDisabledSnake *bool  `json:"is_disabled"`
	IsLocked        *bool  `json:"isLocked"`
	IsLockedSnake   *bool  `json:"is_locked"`
	IsPaused        *bool  `json:"isPaused"`
	IsPausedSnake   *bool  `json:"is_paused"`
}

func (r *statusAccountRequest) normalized() {
	r.MemberID = firstPositiveInt64(r.MemberID, r.MemberIDSnake)
	r.Account = strings.TrimSpace(r.Account)
	if r.IsDisabled == nil {
		r.IsDisabled = r.IsDisabledSnake
	}
	if r.IsLocked == nil {
		r.IsLocked = r.IsLockedSnake
	}
	if r.IsPaused == nil {
		r.IsPaused = r.IsPausedSnake
	}
}

func (h *AccountWriteHandler) Status(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req statusAccountRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req.normalized()
	if req.MemberID == 0 && req.Account == "" {
		writeFail(c, http.StatusBadRequest, "缺少目标账户")
		return
	}
	err := h.db.Transaction(func(tx *gorm.DB) error {
		targetRef, err := resolveAccountRef(tx, req.MemberID, req.Account)
		if err != nil {
			return err
		}
		if err := h.authorizeTarget(tx, actor, targetRef); err != nil {
			return err
		}
		updates := map[string]any{"updated_at": time.Now()}
		if req.IsDisabled != nil {
			updates["is_disabled"] = *req.IsDisabled
		}
		if req.IsLocked != nil {
			updates["is_locked"] = *req.IsLocked
		}
		if req.IsPaused != nil {
			updates["is_paused"] = *req.IsPaused
		}
		if len(updates) == 1 {
			return nil
		}
		return tx.Model(&accountWriteRow{}).Where("member_id = ?", targetRef.MemberID).Updates(updates).Error
	})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	accountWriteOK(c, gin.H{"updated": true})
}

type saveDrawAmountInput struct {
	BalanceGroup int             `json:"balanceGroup"`
	Amount       decimal.Decimal `json:"amount"`
}

type saveDrawRequest struct {
	MemberID             int64                 `json:"memberId"`
	MemberIDSnake        int64                 `json:"member_id"`
	Account              string                `json:"account"`
	OperatorMemberID     int64                 `json:"operatorMemberId"`
	OperatorMemberSnake  int64                 `json:"operator_member_id"`
	OperatorAccount      string                `json:"operatorAccount"`
	OperatorAccountSnake string                `json:"operator_account"`
	SaveToken            string                `json:"saveToken"`
	SaveTokenSnake       string                `json:"save_token"`
	SaveDrawType         int                   `json:"saveDrawType"`
	SaveDrawTypeSnake    int                   `json:"save_draw_type"`
	AmountList           []saveDrawAmountInput `json:"amountList"`
	AmountListSnake      []saveDrawAmountInput `json:"amount_list"`
}

func (r *saveDrawRequest) normalized() {
	r.MemberID = firstPositiveInt64(r.MemberID, r.MemberIDSnake)
	r.OperatorMemberID = firstPositiveInt64(r.OperatorMemberID, r.OperatorMemberSnake)
	r.Account = strings.TrimSpace(r.Account)
	r.OperatorAccount = firstNonEmpty(r.OperatorAccount, r.OperatorAccountSnake)
	r.SaveToken = firstNonEmpty(r.SaveToken, r.SaveTokenSnake)
	if r.SaveDrawType == 0 {
		r.SaveDrawType = r.SaveDrawTypeSnake
	}
	if len(r.AmountList) == 0 {
		r.AmountList = r.AmountListSnake
	}
}

func (h *AccountWriteHandler) resolveSaveDrawOperator(tx *gorm.DB, req saveDrawRequest, target *accountWriteRow) (*accountWriteRow, error) {
	if req.OperatorMemberID != 0 || req.OperatorAccount != "" {
		return resolveAccountRef(tx, req.OperatorMemberID, req.OperatorAccount)
	}
	if target.ParentID == 0 {
		return nil, errAccountWriteTargetMissing
	}
	return lookupAccountByID(tx, target.ParentID)
}

func saveDrawAllowed(tx *gorm.DB, target, operator *accountWriteRow) (bool, error) {
	if target.MemberID == operator.MemberID {
		return false, nil
	}
	if target.ParentID == operator.MemberID {
		return true, nil
	}
	if !target.OverLevelSaveDraw {
		return false, nil
	}
	return strictAncestor(tx, target.ParentID, operator.MemberID)
}

func (h *AccountWriteHandler) saveDrawAccounts(tx *gorm.DB, actor accountWriteActor, req saveDrawRequest, lock bool) (*accountWriteRow, *accountWriteRow, error) {
	target, err := resolveAccountRef(tx, req.MemberID, req.Account)
	if err != nil {
		return nil, nil, err
	}
	if !actor.admin && req.OperatorMemberID == 0 && req.OperatorAccount == "" {
		req.OperatorMemberID = actor.memberID
	}
	operator, err := h.resolveSaveDrawOperator(tx, req, target)
	if err != nil {
		return nil, nil, err
	}
	if operator == nil {
		return nil, nil, errAccountWriteTargetMissing
	}
	if lock {
		locked, err := lockAccountsOrdered(tx, target.MemberID, operator.MemberID)
		if err != nil {
			return nil, nil, err
		}
		target, operator = locked[target.MemberID], locked[operator.MemberID]
	}
	if operator.MemberLevel < 2 || operator.MemberLevel > 10 || (!actor.admin && operator.MemberID != actor.memberID) {
		return nil, nil, errAccountWriteForbidden
	}
	if target.MoneyType != 2 {
		return nil, nil, fmt.Errorf("参数错误(DSD2)")
	}
	allowed, err := saveDrawAllowed(tx, target, operator)
	if err != nil {
		return nil, nil, err
	}
	if !allowed {
		return nil, nil, errAccountWriteForbidden
	}
	return target, operator, nil
}

func saveDrawBalances(target, operator *accountWriteRow) gin.H {
	return gin.H{
		"memberId": target.MemberID, "balance": target.Balance,
		"operatorMemberId": operator.MemberID, "operatorBalance": operator.Balance,
	}
}

func (h *AccountWriteHandler) SaveDrawBalances(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req saveDrawRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req.normalized()
	var data gin.H
	err := h.db.WithContext(c.Request.Context()).Transaction(func(tx *gorm.DB) error {
		target, operator, err := h.saveDrawAccounts(tx, actor, req, false)
		if err != nil {
			return err
		}
		data = saveDrawBalances(target, operator)
		return nil
	}, &sql.TxOptions{Isolation: sql.LevelRepeatableRead, ReadOnly: true})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	accountWriteOK(c, data)
}

func (h *AccountWriteHandler) SaveDraw(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	var req saveDrawRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req.normalized()
	if req.MemberID == 0 && req.Account == "" {
		writeFail(c, http.StatusBadRequest, "缺少目标账户")
		return
	}
	if req.SaveToken == "" || len(req.SaveToken) > 128 {
		writeFail(c, http.StatusBadRequest, "缺少有效 SaveToken")
		return
	}
	if req.SaveDrawType != 1 && req.SaveDrawType != 2 {
		writeFail(c, http.StatusBadRequest, "存取款类型错误")
		return
	}
	total := decimal.Zero
	for _, item := range req.AmountList {
		if item.BalanceGroup != 1 || !item.Amount.IsPositive() || !validMoneyAmount(item.Amount) ||
			!item.Amount.Equal(item.Amount.Round(2)) {
			writeFail(c, http.StatusBadRequest, "金额参数错误")
			return
		}
		total = total.Add(item.Amount)
	}
	if !total.IsPositive() {
		writeFail(c, http.StatusBadRequest, "金额至少有一个大于0")
		return
	}
	var data gin.H
	err := h.db.WithContext(c.Request.Context()).Transaction(func(tx *gorm.DB) error {
		target, operator, err := h.saveDrawAccounts(tx, actor, req, true)
		if err != nil {
			return err
		}
		refID := "save-draw:" + req.SaveToken
		signed := total
		if req.SaveDrawType == 2 {
			signed = total.Neg()
		}
		var prior accountWriteLog
		priorErr := tx.Where("member_id = ? AND ref_id = ?", target.MemberID, refID).First(&prior).Error
		if priorErr == nil {
			if prior.Amount.Equal(signed) {
				data = saveDrawBalances(target, operator)
				data["replayed"] = true
				return nil
			}
			return fmt.Errorf("SaveToken 已用于其他金额")
		}
		if !errors.Is(priorErr, gorm.ErrRecordNotFound) {
			return priorErr
		}
		targetBalance := target.Balance
		operatorBalance := operator.Balance
		if req.SaveDrawType == 1 {
			if total.GreaterThan(operator.Balance) {
				return fmt.Errorf("不得大于上级金额")
			}
			targetBalance = targetBalance.Add(total)
			operatorBalance = operatorBalance.Sub(total)
			if err := insertBalanceLog(tx, target.MemberID, "cash_deposit", total, targetBalance, refID, "现金存款"); err != nil {
				return err
			}
			if err := insertBalanceLog(tx, operator.MemberID, "cash_deposit_out", total.Neg(), operatorBalance, refID, "下级现金存款"); err != nil {
				return err
			}
		} else {
			if total.GreaterThan(target.Balance) {
				return fmt.Errorf("不得大于本级金额")
			}
			targetBalance = targetBalance.Sub(total)
			operatorBalance = operatorBalance.Add(total)
			if err := insertBalanceLog(tx, target.MemberID, "cash_withdraw", total.Neg(), targetBalance, refID, "现金取款"); err != nil {
				return err
			}
			if err := insertBalanceLog(tx, operator.MemberID, "cash_withdraw_in", total, operatorBalance, refID, "下级现金取款"); err != nil {
				return err
			}
		}
		if err := updateAccountBalance(tx, target.MemberID, targetBalance); err != nil {
			return err
		}
		if err := updateAccountBalance(tx, operator.MemberID, operatorBalance); err != nil {
			return err
		}
		target.Balance, operator.Balance = targetBalance, operatorBalance
		data = saveDrawBalances(target, operator)
		data["replayed"] = false
		return nil
	})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	accountWriteOK(c, data)
}

type recycleRequest struct {
	MemberID      int64  `json:"memberId"`
	MemberIDSnake int64  `json:"member_id"`
	Account       string `json:"account"`
}

func (r *recycleRequest) normalized() {
	r.MemberID = firstPositiveInt64(r.MemberID, r.MemberIDSnake)
	r.Account = strings.TrimSpace(r.Account)
}

func (h *AccountWriteHandler) Recycle(c *gin.Context) {
	actor, ok := h.authenticate(c)
	if !ok {
		writeFail(c, http.StatusUnauthorized, "未授权")
		return
	}
	if !actor.admin {
		writeFail(c, http.StatusForbidden, "无权回收剩余额度")
		return
	}
	var req recycleRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		writeFail(c, http.StatusBadRequest, "参数错误")
		return
	}
	req.normalized()
	if req.MemberID == 0 && req.Account == "" {
		writeFail(c, http.StatusBadRequest, "缺少目标账户")
		return
	}
	var targetID int64
	err := h.db.Transaction(func(tx *gorm.DB) error {
		targetRef, err := resolveAccountRef(tx, req.MemberID, req.Account)
		if err != nil {
			return err
		}
		lockIDs := []int64{targetRef.MemberID}
		if targetRef.ParentID != 0 {
			lockIDs = append(lockIDs, targetRef.ParentID)
		}
		locked, err := lockAccountsOrdered(tx, lockIDs...)
		if err != nil {
			return err
		}
		target := locked[targetRef.MemberID]
		if target.MoneyType != 1 {
			return fmt.Errorf("参数错误(RB2)")
		}
		amount := target.Balance
		if !amount.IsPositive() {
			return fmt.Errorf("参数错误(RB3)")
		}
		var childCredit decimal.Decimal
		if err := tx.Table("accounts").Where("parent_id = ?", target.MemberID).
			Select("COALESCE(SUM(credit),0)").Scan(&childCredit).Error; err != nil {
			return err
		}
		newCredit := target.Credit.Sub(amount)
		if newCredit.LessThan(childCredit) {
			return fmt.Errorf("回收额度不能低于已分配给下级的额度")
		}
		refID := fmt.Sprintf("recycle:%d:%d", target.MemberID, time.Now().UnixNano())
		if err := tx.Model(&accountWriteRow{}).Where("member_id = ?", target.MemberID).
			Updates(map[string]any{"balance": decimal.Zero, "credit": newCredit, "updated_at": time.Now()}).Error; err != nil {
			return err
		}
		if err := insertBalanceLog(tx, target.MemberID, "credit_recycle", amount.Neg(), decimal.Zero, refID, "剩余额度回收"); err != nil {
			return err
		}
		if target.ParentID != 0 {
			parent := locked[target.ParentID]
			parentBalance := parent.Balance.Add(amount)
			if err := updateAccountBalance(tx, parent.MemberID, parentBalance); err != nil {
				return err
			}
			if err := insertBalanceLog(tx, parent.MemberID, "credit_recycle_in", amount, parentBalance, refID, "下级剩余额度回收"); err != nil {
				return err
			}
		}
		targetID = target.MemberID
		return nil
	})
	if err != nil {
		writeAccountError(c, err)
		return
	}
	target, err := lookupAccountByID(h.db, targetID)
	if err != nil || target == nil {
		writeAccountError(c, errAccountWriteTargetMissing)
		return
	}
	accountWriteOK(c, gin.H{"memberId": target.MemberID, "balance": target.Balance, "credit": target.Credit})
}

func writeAccountError(c *gin.Context, err error) {
	switch {
	case errors.Is(err, errAccountWriteTargetMissing):
		writeFail(c, http.StatusBadRequest, "目标账户不存在")
	case errors.Is(err, errAccountWriteRefConflict):
		writeFail(c, http.StatusBadRequest, "member_id 与账号名指向不同账户")
	case errors.Is(err, errAccountWriteForbidden):
		writeFail(c, http.StatusForbidden, "无权操作目标账户")
	default:
		writeFail(c, http.StatusBadRequest, err.Error())
	}
}
