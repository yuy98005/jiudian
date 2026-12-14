package bet

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"regexp"

	"gorm.io/gorm"
)

var operationID = regexp.MustCompile(`^[A-Za-z0-9_-]{16,64}$`)

func (s *Service) placeOnce(ctx context.Context, memberID int64, req PlaceRequest, key string) (*PlaceOutcome, error) {
	if key == "" {
		return s.Place(ctx, memberID, req)
	}
	if !operationID.MatchString(key) {
		return &PlaceOutcome{Status: 2, Message: "提交标识格式错误"}, nil
	}
	payload, err := json.Marshal(req)
	if err != nil {
		return nil, err
	}
	hash := fmt.Sprintf("%x", sha256.Sum256(payload))
	var result *PlaceOutcome
	err = s.db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
		// The unique insert waits for a concurrent owner to commit or roll back.
		claim := tx.Exec(`INSERT INTO bet_receipts (member_id, operation_id, request_hash)
			VALUES (?, ?, ?) ON CONFLICT (member_id, operation_id) DO NOTHING`, memberID, key, hash)
		if claim.Error != nil {
			return claim.Error
		}
		if claim.RowsAffected == 0 {
			var previous, receipt string
			if err := tx.Raw(`SELECT request_hash, outcome::text FROM bet_receipts
				WHERE member_id = ? AND operation_id = ?`, memberID, key).Row().Scan(&previous, &receipt); err != nil {
				return err
			}
			if previous != hash {
				result = &PlaceOutcome{Status: 2, Message: "提交标识已用于其他内容，请核对注单"}
				return nil
			}
			return json.Unmarshal([]byte(receipt), &result)
		}
		// Place's nested transaction and the receipt must commit together.
		scoped := *s
		scoped.db = tx
		out, err := scoped.Place(ctx, memberID, req)
		if err != nil {
			return err
		}
		result = out
		receipt, err := json.Marshal(out)
		if err != nil {
			return err
		}
		return tx.Exec(`UPDATE bet_receipts SET outcome = ?::jsonb
			WHERE member_id = ? AND operation_id = ?`, string(receipt), memberID, key).Error
	})
	if err != nil {
		return nil, err
	}
	return result, nil
}
