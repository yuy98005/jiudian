package bet

import (
	"errors"
	"fmt"

	"gorm.io/gorm"
)

func accountChainBetBlock(tx *gorm.DB, member accountMoneyRow) (string, error) {
	if member.IsDisabled || member.IsLocked {
		return "账号已停用或锁定", nil
	}
	if member.IsPaused {
		return "用户当前账号已被停押", nil
	}
	seen := map[int64]bool{member.MemberID: true}
	for parentID := member.ParentID; parentID != 0; {
		if seen[parentID] {
			return "", fmt.Errorf("账户链存在环 member=%d", member.MemberID)
		}
		seen[parentID] = true
		var parent struct {
			MemberID   int64 `gorm:"column:member_id"`
			ParentID   int64 `gorm:"column:parent_id"`
			IsDisabled bool  `gorm:"column:is_disabled"`
			IsPaused   bool  `gorm:"column:is_paused"`
		}
		err := tx.Table("accounts").Select("member_id", "parent_id", "is_disabled", "is_paused").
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
		parentID = parent.ParentID
	}
	return "", nil
}
