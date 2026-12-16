package store

import (
	"context"
	"fmt"
	"log"
	"time"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// CreditResetter 实现用户定案：信用模式(MoneyType=1)跨自然日 Balance 重置为 Credit；
// 现金模式(MoneyType=2)不重置。首次接管 NULL 标记时只初始化日期，不清改既有余额。
type CreditResetter struct {
	db  *gorm.DB
	now func() time.Time
}

// SetClock 注入测试时钟；生产 Run 仍使用实时时钟。
func (r *CreditResetter) SetClock(now func() time.Time) {
	r.now = now
}

func NewCreditResetter(db *gorm.DB) *CreditResetter {
	return &CreditResetter{db: db, now: time.Now}
}

type creditAccountRow struct {
	MemberID       int64           `gorm:"column:member_id;primaryKey"`
	Balance        decimal.Decimal `gorm:"column:balance"`
	Credit         decimal.Decimal `gorm:"column:credit"`
	MoneyType      int16           `gorm:"column:money_type"`
	MemberLevel    int16           `gorm:"column:member_level"`
	ParentID       int64           `gorm:"column:parent_id"`
	CreditResetDay *time.Time      `gorm:"column:credit_reset_day"`
}

func (creditAccountRow) TableName() string { return "accounts" }

type creditBalanceLog struct {
	MemberID     int64           `gorm:"column:member_id"`
	ChangeType   string          `gorm:"column:change_type"`
	Amount       decimal.Decimal `gorm:"column:amount"`
	BalanceAfter decimal.Decimal `gorm:"column:balance_after"`
	RefID        string          `gorm:"column:ref_id"`
	Remark       string          `gorm:"column:remark"`
}

func (creditBalanceLog) TableName() string { return "balance_logs" }

var creditLocation = func() *time.Location {
	loc, err := time.LoadLocation("Asia/Shanghai")
	if err != nil {
		return time.FixedZone("Asia/Shanghai", 8*60*60)
	}
	return loc
}()

func localDay(t time.Time) time.Time {
	l := t.In(creditLocation)
	return time.Date(l.Year(), l.Month(), l.Day(), 0, 0, 0, 0, l.Location())
}

// ResetDue scans both credit tasks and returns the number of daily resets.
func (r *CreditResetter) ResetDue(ctx context.Context) (int, error) {
	now := r.now().In(creditLocation)
	today := localDay(now)
	ids := make([]int64, 0)
	if err := r.db.WithContext(ctx).Model(&creditAccountRow{}).
		Where("money_type = 1 AND (credit_reset_day IS NULL OR credit_reset_day < ?)", today).
		Order("member_id").Limit(500).Pluck("member_id", &ids).Error; err != nil {
		return 0, err
	}
	resetCount := 0
	for _, memberID := range ids {
		reset, err := r.resetOne(ctx, memberID, today)
		if err != nil {
			return resetCount, err
		}
		if reset {
			resetCount++
		}
	}
	if now.Hour() >= 6 {
		return resetCount, r.applyNextDayCredit(ctx, today)
	}
	return resetCount, nil
}

func (r *CreditResetter) resetOne(ctx context.Context, memberID int64, today time.Time) (bool, error) {
	reset := false
	err := r.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		var row creditAccountRow
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("member_id = ?", memberID).First(&row).Error; err != nil {
			return err
		}
		if row.MoneyType != 1 {
			return nil
		}
		if row.CreditResetDay == nil {
			// 对齐 sim：首次接管只建立日期锚点，避免把迁移前余额误当成前日欠款清空。
			return tx.Model(&creditAccountRow{}).Where("member_id = ?", memberID).
				Updates(map[string]any{"credit_reset_day": today, "updated_at": time.Now()}).Error
		}
		last := localDay(*row.CreditResetDay)
		if !last.Before(today) {
			return nil
		}
		var childCredit decimal.Decimal
		if err := tx.Table("accounts").Where("parent_id = ?", memberID).
			Select("COALESCE(SUM(credit),0)").Scan(&childCredit).Error; err != nil {
			return err
		}
		resetTarget := row.Credit.Sub(childCredit)
		diff := resetTarget.Sub(row.Balance)
		if err := tx.Model(&creditAccountRow{}).Where("member_id = ?", memberID).
			Updates(map[string]any{"balance": resetTarget, "credit_reset_day": today, "updated_at": time.Now()}).Error; err != nil {
			return err
		}
		if !diff.IsZero() {
			entry := creditBalanceLog{
				MemberID:     memberID,
				ChangeType:   "credit_daily_reset",
				Amount:       diff,
				BalanceAfter: resetTarget,
				RefID:        fmt.Sprintf("credit-reset-%d-%s", memberID, today.Format("20060102")),
				Remark:       "信用模式每日额度重置",
			}
			if err := tx.Create(&entry).Error; err != nil {
				return err
			}
		}
		reset = true
		return nil
	})
	return reset, err
}

// Run 每分钟检查一次。重置是账务操作，不靠请求路径隐式触发，避免漏扫。
func (r *CreditResetter) Run(ctx context.Context, interval time.Duration) {
	if interval <= 0 {
		interval = time.Minute
	}
	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	for {
		if _, err := r.ResetDue(ctx); err != nil {
			log.Printf("credit schedule scan failed: %v", err)
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}
