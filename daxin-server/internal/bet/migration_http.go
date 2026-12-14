package bet

import (
	"crypto/subtle"
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// 迁移注单导入：未结注单（真实编码体系）按 serial_no 幂等搬入 Go，
// bet_shares 快照按切换时刻账户树配置重算（loadShareChain 单一实现），
// 导入不扣款不写 bet 流水——期初余额已是扣注后的值，重复扣款会双倍。
// 连码/组合注单第一阶段拒绝并显式报告（迁移验收允许"记录无法安全映射的行"）。

type MigrationHandler struct {
	db       *gorm.DB
	adminKey string
	catalog  *OddsCatalog
	now      func() time.Time
}

func NewMigrationHandler(db *gorm.DB, adminKey string, catalog *OddsCatalog) *MigrationHandler {
	return &MigrationHandler{db: db, adminKey: adminKey, catalog: catalog, now: time.Now}
}

func (h *MigrationHandler) RegisterRoutes(r *gin.Engine) {
	r.POST("/api/internal/migration/import-bets", h.ImportBets)
}

type importBetItem struct {
	SerialNo   int64           `json:"SerialNo"`
	Account    string          `json:"Account"`
	GameID     int             `json:"GameId"`
	PeriodNo   string          `json:"PeriodNo"`
	BetNo      int             `json:"BetNo"`
	BetNoName  string          `json:"BetNoName"`
	Odds       decimal.Decimal `json:"Odds"`
	BetMoney   decimal.Decimal `json:"BetMoney"`
	UnitCount  int             `json:"UnitCount"`
	TotalMoney decimal.Decimal `json:"TotalMoney"`
	HandicapID int             `json:"HandicapId"`
	BetTime    string          `json:"BetTime"`
}

type importBetResult struct {
	SerialNo int64  `json:"SerialNo"`
	Outcome  string `json:"Outcome"` // imported / duplicate / rejected
	Reason   string `json:"Reason,omitempty"`
	BetID    uint64 `json:"BetId,omitempty"`
	Shares   int    `json:"Shares,omitempty"`
}

func (h *MigrationHandler) authorized(c *gin.Context) bool {
	if h.adminKey == "" {
		c.JSON(http.StatusServiceUnavailable, gin.H{"Status": 0, "Message": "迁移接口未配置管理令牌"})
		return false
	}
	if subtle.ConstantTimeCompare([]byte(c.GetHeader("X-Admin-Token")), []byte(h.adminKey)) != 1 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Message": "管理令牌无效"})
		return false
	}
	return true
}

// ImportBets POST /api/internal/migration/import-bets {"Bets":[...]}
// 逐注独立事务：单注失败不回滚批内其他注，结果逐项返回。
func (h *MigrationHandler) ImportBets(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	var req struct {
		Bets []importBetItem `json:"Bets"`
	}
	if err := c.ShouldBindJSON(&req); err != nil || len(req.Bets) == 0 {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(IB1)"})
		return
	}
	if len(req.Bets) > 200 {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(IB2)"})
		return
	}
	results := make([]importBetResult, 0, len(req.Bets))
	imported, dup, rejected := 0, 0, 0
	for _, item := range req.Bets {
		res := h.importOne(item)
		results = append(results, res)
		switch res.Outcome {
		case "imported":
			imported++
		case "duplicate":
			dup++
		default:
			rejected++
		}
	}
	c.JSON(http.StatusOK, gin.H{
		"Status": 1,
		"Data": gin.H{
			"Results":  results,
			"Imported": imported,
			"Duplicate": dup,
			"Rejected": rejected,
		},
	})
}

func (h *MigrationHandler) importOne(item importBetItem) (res importBetResult) {
	res = importBetResult{SerialNo: item.SerialNo, Outcome: "rejected"}
	reject := func(reason string) importBetResult {
		res.Outcome = "rejected"
		res.Reason = reason
		return res
	}
	if item.SerialNo <= 0 {
		return reject("serial_no 无效")
	}
	account := strings.TrimSpace(item.Account)
	if account == "" {
		return reject("账户名为空")
	}
	if item.GameID <= 0 || strings.TrimSpace(item.PeriodNo) == "" || item.BetNo <= 0 {
		return reject("游戏/期号/玩法参数缺失")
	}
	if !item.Odds.IsPositive() || !item.TotalMoney.IsPositive() {
		return reject("赔率或金额非正数")
	}
	betTime, err := time.ParseInLocation("2006-01-02 15:04:05", strings.TrimSpace(item.BetTime), time.Local)
	if err != nil {
		return reject("BetTime 格式错误（需要 2006-01-02 15:04:05）")
	}

	err = h.db.Transaction(func(tx *gorm.DB) error {
		// 幂等：serial_no 已存在即跳过（重跑不重复账）
		var cnt int64
		if err := tx.Model(&Bet{}).Where("serial_no = ?", item.SerialNo).Count(&cnt).Error; err != nil {
			return err
		}
		if cnt > 0 {
			res = importBetResult{SerialNo: item.SerialNo, Outcome: "duplicate"}
			return nil
		}

		// 账户按名解析（原始/别名不区分大小写），必须是在册会员
		var member accountMoneyRow
		lookup := tx.Where("lower(account) = lower(?) OR lower(custom_account) = lower(?)", account, account).First(&member)
		if errors.Is(lookup.Error, gorm.ErrRecordNotFound) {
			res = reject("账户不存在")
			return nil
		}
		if lookup.Error != nil {
			return lookup.Error
		}
		if member.MemberLevel != 11 {
			res = reject("非会员账户不能持有注单")
			return nil
		}
		if !IsSupportedBet(item.GameID, item.BetNo) {
			res = reject("玩法未接入后端结算")
			return nil
		}

		// bet_no → 设置组映射与正常下注同源
		group, err := lookupSettingGroup(tx, item.GameID, item.BetNo)
		if err != nil {
			return err
		}
		if group == nil {
			res = reject("bet_item_setting_map 缺投注项")
			return nil
		}
		settingMarketID := group.SettingMarketID

		// market_type_id 与正常下注同源（真实站蓝图静态基线）
		marketTypeID := 0
		if h.catalog != nil {
			if base, ok := h.catalog.Lookup(item.GameID, item.BetNo); ok {
				marketTypeID = base.MarketTypeID
			}
		}
		if isCombinationMarket(marketTypeID) {
			res = reject("连码/组合注单暂不支持搬迁（须人工结算后迁移）")
			return nil
		}

		handicapID := item.HandicapID
		if handicapID < 1 || handicapID > 9 {
			handicapID = member.HandicapID
		}
		if handicapID < 1 {
			handicapID = 1
		}

		// 快照重算：切换时刻账户链配置，注单成交赔率固化
		chain, companyLeft, chainErr := loadShareChain(tx, member, item.GameID, settingMarketID, handicapID, item.Odds, h.now())
		if chainErr != nil {
			res = reject("快照构造失败：" + chainErr.Error())
			return nil
		}
		shareRows, shareErr := ComputeShares(chain, companyLeft, companyTotalHoldDefault)
		if shareErr != nil {
			res = reject("占成计算失败：" + shareErr.Error())
			return nil
		}

		unitCount := item.UnitCount
		if unitCount < 1 {
			unitCount = 1
		}
		snapshot, _ := json.Marshal(map[string]any{
			"source":     "migration",
			"serial_no":  item.SerialNo,
			"imported_at": h.now().Format("2006-01-02 15:04:05"),
		})
		row := &Bet{
			MemberID:         member.MemberID,
			SerialNo:         item.SerialNo,
			GameID:           item.GameID,
			PeriodNo:         item.PeriodNo,
			BetNo:            item.BetNo,
			MarketTypeID:     marketTypeID,
			BetNoName:        item.BetNoName,
			Odds:             item.Odds,
			BetMoney:         item.BetMoney,
			UnitCount:        unitCount,
			TotalMoney:       item.TotalMoney,
			WaterRate:        chain[0].WaterRate,
			HandicapID:       handicapID,
			FinanceSnapshot:  json.RawMessage(snapshot),
			CombinationItems: nil,
			SettingMarketID:  settingMarketID,
			ItemKey:          strconv.Itoa(item.BetNo),
			BetStatus:        1,
			SettleStatus:     0,
			CreatedAt:        betTime,
			UpdatedAt:        h.now(),
		}
		if err := tx.Create(row).Error; err != nil {
			return err
		}
		for j := range shareRows {
			shareRows[j].BetID = row.ID
			if err := tx.Create(&shareRows[j]).Error; err != nil {
				return err
			}
		}
		if err := bumpExposure(tx, row, shareRows); err != nil {
			return err
		}
		// 不扣余额、不写 bet 流水：期初余额已是扣注后的值
		res = importBetResult{SerialNo: item.SerialNo, Outcome: "imported", BetID: row.ID, Shares: len(shareRows)}
		return nil
	})
	if err != nil {
		return importBetResult{SerialNo: item.SerialNo, Outcome: "rejected", Reason: "事务失败：" + err.Error()}
	}
	return res
}

