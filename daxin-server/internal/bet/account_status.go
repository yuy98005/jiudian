package bet

import (
	"errors"
	"fmt"
	"time"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

func accountChainBetBlock(tx *gorm.DB, member accountMoneyRow, now time.Time) (string, error) {
	reason, err := accountChainBlock(tx, member, true)
	if err != nil || reason != "" || member.MemberLevel != 11 || !member.MaxLostMoney.IsPositive() {
		return reason, err
	}

	// D27 uses daily member loss. Use the ledger's business day and count only
	// settled, valid bets; do not turn a day-scoped decision into a persistent flag.
	start := businessDayStart(now)
	var net decimal.Decimal
	if err := tx.Raw(`SELECT COALESCE(SUM(net_profit_money), 0) FROM bets
		WHERE member_id = ? AND created_at >= ? AND created_at < ?
		  AND bet_status = 1 AND settle_status = 1`,
		member.MemberID, start, start.AddDate(0, 0, 1)).Row().Scan(&net); err != nil {
		return "", err
	}
	if net.Neg().GreaterThanOrEqual(member.MaxLostMoney) {
		return "用户当前账号已达亏损限额", nil
	}
	return "", nil
}

func accountChainBlock(tx *gorm.DB, member accountMoneyRow, checkLossLimit bool) (string, error) {
	if member.IsDisabled || member.IsLocked {
		return "账号已停用或锁定", nil
	}
	if member.IsPaused {
		return "用户当前账号已被停押", nil
	}
	ancestorLossLimited := false
	seen := map[int64]bool{member.MemberID: true}
	for parentID := member.ParentID; parentID != 0; {
		if seen[parentID] {
			return "", fmt.Errorf("账户链存在环 member=%d", member.MemberID)
		}
		seen[parentID] = true
		var parent struct {
			MemberID      int64 `gorm:"column:member_id"`
			ParentID      int64 `gorm:"column:parent_id"`
			IsDisabled    bool  `gorm:"column:is_disabled"`
			IsPaused      bool  `gorm:"column:is_paused"`
			IsLossLimited bool  `gorm:"column:is_loss_limited"`
		}
		err := tx.Table("accounts").Select("member_id", "parent_id", "is_disabled", "is_paused", "is_loss_limited").
			Where("member_id = ?", parentID).First(&parent).Error
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return "", fmt.Errorf("账户链断裂：上级 %d 不存在", parentID)
		}
		if err != nil {
			return "", err
		}
		if parent.IsDisabled {
			return "账号已停用或锁定", nil
		}
		if parent.IsPaused {
			return "用户当前账号已被停押", nil
		}
		ancestorLossLimited = ancestorLossLimited || parent.IsLossLimited
		parentID = parent.ParentID
	}
	// Explicit reached-limit status is inherited without changing market controls.
	if checkLossLimit && member.IsLossLimited {
		return "用户当前账号已达亏损限额", nil
	}
	if checkLossLimit && ancestorLossLimited {
		return "上级账号已达亏损限额", nil
	}
	return "", nil
}
