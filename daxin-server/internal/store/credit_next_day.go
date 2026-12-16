package store

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/shopspring/decimal"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// Group 1 updated_at is written when the pending setting is saved or canceled.
// Only yesterday's settings are due; missing the entire effective day does not backfill.
const pendingCreditFilter = `balance_group = 1 AND next_day_enabled
	AND account_credit.updated_at >= ? AND account_credit.updated_at < ?`

func (r *CreditResetter) applyNextDayCredit(ctx context.Context, today time.Time) error {
	type candidate struct{ MemberID, ParentID int64 }
	yesterday := today.AddDate(0, 0, -1)
	var due []candidate
	if err := r.db.WithContext(ctx).Table("account_credit").
		Select("a.member_id, a.parent_id").
		Joins("JOIN accounts a ON a.member_id = account_credit.member_id").
		Joins("LEFT JOIN accounts p ON p.member_id = a.parent_id").
		Where(pendingCreditFilter, yesterday, today).
		Where("a.money_type = 1 AND a.member_level = 11 AND a.credit_reset_day = ?", today).
		Where("(p.member_id IS NULL OR p.money_type <> 1 OR p.credit_reset_day = ?)", today).
		Order("a.member_id").Scan(&due).Error; err != nil {
		return err
	}
	var scanErr error
	for _, row := range due {
		if err := r.applyPendingCredit(ctx, row.MemberID, row.ParentID, today); err != nil {
			scanErr = errors.Join(scanErr, fmt.Errorf("next-day credit member %d: %w", row.MemberID, err))
		}
	}
	return scanErr
}

func (r *CreditResetter) applyPendingCredit(ctx context.Context, memberID, parentID int64, today time.Time) error {
	return r.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		// Use the same lock order as the account-settings write path; recheck
		// eligibility after locking, including a concurrent cancellation or rerun.
		var rows []creditAccountRow
		if err := tx.Clauses(clause.Locking{Strength: "UPDATE"}).
			Where("member_id IN ?", []int64{memberID, parentID}).Order("member_id").Find(&rows).Error; err != nil {
			return err
		}
		var member, parent *creditAccountRow
		for i := range rows {
			if rows[i].MemberID == memberID {
				member = &rows[i]
			} else if rows[i].MoneyType == 1 {
				parent = &rows[i]
			}
		}
		resetToday := func(row *creditAccountRow) bool {
			return row.CreditResetDay != nil && localDay(*row.CreditResetDay).Equal(today)
		}
		if member == nil || member.MoneyType != 1 || member.MemberLevel != 11 ||
			member.ParentID != parentID || !resetToday(member) || (parent != nil && !resetToday(parent)) {
			return nil
		}
		var pending struct{ NextDayAmount decimal.Decimal }
		err := tx.Table("account_credit").Select("next_day_amount").Where("member_id = ?", memberID).
			Where(pendingCreditFilter, today.AddDate(0, 0, -1), today).
			Clauses(clause.Locking{Strength: "UPDATE"}).Take(&pending).Error
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil
		}
		if err != nil {
			return err
		}

		delta := pending.NextDayAmount.Sub(member.Credit)
		balance := member.Balance.Add(delta)
		ref := fmt.Sprintf("credit-next-day-%d-%s", memberID, today.Format("20060102"))
		// GORM updates member in place, so format the audit while it still holds the old values.
		detail := fmt.Sprintf("%s credit %s -> %s; balance %s -> %s",
			ref, member.Credit, pending.NextDayAmount, member.Balance, balance)
		if err := tx.Model(member).Updates(map[string]any{
			"credit": pending.NextDayAmount, "balance": balance, "updated_at": time.Now(),
		}).Error; err != nil {
			return err
		}
		if !delta.IsZero() {
			if err := tx.Create(&creditBalanceLog{
				MemberID: memberID, ChangeType: "credit_adjust", Amount: delta,
				BalanceAfter: balance, RefID: ref, Remark: "次日信用额度生效",
			}).Error; err != nil {
				return err
			}
			if parent != nil {
				parentBalance := parent.Balance.Sub(delta)
				if err := tx.Model(parent).Updates(map[string]any{
					"balance": parentBalance, "updated_at": time.Now(),
				}).Error; err != nil {
					return err
				}
				if err := tx.Create(&creditBalanceLog{
					MemberID: parent.MemberID, ChangeType: "credit_assign", Amount: delta.Neg(),
					BalanceAfter: parentBalance, RefID: ref, Remark: "下级次日信用额度生效",
				}).Error; err != nil {
					return err
				}
			}
		}
		if err := tx.Exec(`INSERT INTO member_manage_logs (member_id, action, detail, operator)
			VALUES (?, 'credit_next_day', ?, 'system')`, memberID, detail).Error; err != nil {
			return err
		}
		return tx.Exec(`UPDATE account_credit
			SET amount = ?, balance = ?, next_day_enabled = false, next_day_amount = 0, updated_at = clock_timestamp()
			WHERE member_id = ? AND balance_group = 1`, pending.NextDayAmount, balance, memberID).Error
	})
}
