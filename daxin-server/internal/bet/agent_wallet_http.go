package bet

import (
	"net/http"
	"strings"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

// 代理端账户树金额桥接：sim 的 GetMemberList/GetMemberSetting 逐行裁决后，
// 对 Go 管辖账户批量拉取权威钱包（信用额度+余额），避免逐行 N 次 HTTP。
// 与会员账本同源：accounts 表的 credit/balance 即 Go 账房实时值。

type agentWalletRow struct {
	Account   string          `json:"Account"`
	MemberID  int64           `json:"MemberId"`
	Balance   decimal.Decimal `json:"Balance"`
	Credit    decimal.Decimal `json:"Credit"`
	MoneyType int16           `json:"MoneyType"`
}

// Wallets GET /api/internal/agent/wallets?accounts=name1,name2,...
// 未命中的名字放入 Missing，调用方据此回退本地值——空结果不代表零余额。
func (h *MemberLedgerHandler) Wallets(c *gin.Context) {
	if !h.authorized(c) {
		return
	}
	raw := strings.TrimSpace(c.Query("accounts"))
	if raw == "" {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(AW1)"})
		return
	}
	names := make([]string, 0, 64)
	seen := map[string]bool{}
	for _, part := range strings.Split(raw, ",") {
		name := strings.TrimSpace(part)
		if name == "" || seen[strings.ToLower(name)] {
			continue
		}
		seen[strings.ToLower(name)] = true
		names = append(names, name)
	}
	if len(names) == 0 {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(AW1)"})
		return
	}
	if len(names) > 200 {
		c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "参数错误(AW2)"})
		return
	}
	var rows []accountMoneyRow
	if err := h.db.Where("account IN ? OR custom_account IN ?", names, names).Find(&rows).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Message": "钱包查询错误"})
		return
	}
	byName := map[string]accountMoneyRow{}
	for _, row := range rows {
		byName[strings.ToLower(row.Account)] = row
		if row.CustomAccount != "" {
			byName[strings.ToLower(row.CustomAccount)] = row
		}
	}
	matched := map[int64]bool{}
	wallets := make([]agentWalletRow, 0, len(rows))
	missing := make([]string, 0)
	for _, name := range names {
		row, ok := byName[strings.ToLower(name)]
		if !ok {
			missing = append(missing, name)
			continue
		}
		if matched[row.MemberID] {
			continue
		}
		matched[row.MemberID] = true
		wallets = append(wallets, agentWalletRow{
			Account: row.Account, MemberID: row.MemberID,
			Balance: row.Balance, Credit: row.Credit, MoneyType: row.MoneyType,
		})
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"Wallets": wallets, "Missing": missing,
	}})
}
