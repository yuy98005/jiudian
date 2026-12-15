package bet

import (
	"errors"
	"fmt"

	"gorm.io/gorm"
)

func accountChainBetBlock(tx *gorm.DB, member accountMoneyRow) (string, error) {
	return accountChainBlock(tx, member, true)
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
	// D32 consumes the reached-limit status; it does not change market controls.
	if checkLossLimit && member.IsLossLimited {
		return "用户当前账号已达亏损限额", nil
	}
	if checkLossLimit && ancestorLossLimited {
		return "上级账号已达亏损限额", nil
	}
	return "", nil
}
