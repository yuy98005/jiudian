package bet

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"strings"

	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

// Only the authenticated sim bridge may attest the sim-side permission pool and
// supply archived cells. The browser cannot supply either part of this envelope.
type plateChange struct {
	RequestID  string `json:"requestId"`
	Expected   *int64 `json:"expectedVersion"`
	Handicap   int    `json:"handicapId"`
	Allowed    []int  `json:"allowed"`
	Operator   string `json:"operator"`
	OperatorID int64  `json:"operatorId"`
	Confirm    bool   `json:"confirm,omitempty"`
}

type plateResult struct {
	MemberID  int64            `json:"memberId"`
	Account   string           `json:"account"`
	GameID    int              `json:"gameId"`
	Handicap  int              `json:"handicapId"`
	RequestID string           `json:"requestId"`
	Version   int64            `json:"version"`
	Items     []limitWaterItem `json:"items"`
	Confirmed bool             `json:"confirmed"`
}

func matchesPlateIdentity(tx *gorm.DB, row *accountMoneyRow, id int64, name string) (bool, error) {
	if name == "" || (id != 0 && id != row.MemberID) || !(strings.EqualFold(row.Account, name) || strings.EqualFold(row.CustomAccount, name)) {
		return false, nil
	}
	var count int64
	err := tx.Table("accounts").Where("lower(account)=lower(?) OR lower(custom_account)=lower(?)", name, name).Count(&count).Error
	return count == 1, err
}

func (b limitWaterRequest) beginPlate(tx *gorm.DB, target *accountMoneyRow, actor string) (*plateResult, string, error) {
	p := b.Plate
	invalid := fmt.Errorf("盘口同步：身份、授权或版本不一致")
	if !strings.HasPrefix(actor, "admin:") || target.MemberLevel != 11 || p.Expected == nil || *p.Expected < 0 || len(p.RequestID) == 0 || len(p.RequestID) > 64 || p.Handicap < 1 || p.Handicap > 9 {
		return nil, "", invalid
	}
	ok, err := matchesPlateIdentity(tx, target, b.MemberID, b.Account)
	if err != nil {
		return nil, "", err
	}
	if !ok {
		return nil, "", invalid
	}
	allowed := false
	for _, h := range p.Allowed {
		if h == p.Handicap {
			allowed = true
		}
	}
	if !allowed {
		return nil, "", invalid
	}
	// Lock ancestors in the same direction as the target. Legacy limit writes
	// acquire the account lock as well, including when no parent cell exists yet.
	parent := target.ParentID
	level := target.MemberLevel
	for parent != 0 {
		var row accountMoneyRow
		if err := tx.Clauses(clause.Locking{Strength: "SHARE"}).Where("member_id=?", parent).First(&row).Error; err != nil {
			return nil, "", err
		}
		if row.MemberLevel < 1 || row.MemberLevel >= level {
			return nil, "", invalid
		}
		if p.Operator == "" && p.OperatorID == 0 {
			break
		}
		match, err := matchesPlateIdentity(tx, &row, p.OperatorID, p.Operator)
		if err != nil {
			return nil, "", err
		}
		if match {
			break
		}
		parent, level = row.ParentID, row.MemberLevel
	}
	if parent == 0 && (p.Operator != "" || p.OperatorID != 0) {
		return nil, "", invalid
	}
	confirm := p.Confirm
	p.Confirm = false
	raw, err := json.Marshal(b)
	p.Confirm = confirm
	if err != nil {
		return nil, "", err
	}
	hash := fmt.Sprintf("%x", sha256.Sum256(raw))
	var latest struct {
		Version                        int64
		RequestID, RequestHash, Result string
	}
	if err := tx.Raw("SELECT version,request_id,request_hash,result FROM member_plate_receipts WHERE member_id=? ORDER BY version DESC LIMIT 1", target.MemberID).Scan(&latest).Error; err != nil {
		return nil, "", err
	}
	if latest.RequestID == p.RequestID {
		if latest.RequestHash != hash {
			return nil, "", invalid
		}
		var result plateResult
		if err := json.Unmarshal([]byte(latest.Result), &result); err != nil {
			return nil, "", err
		}
		if result.Handicap != target.HandicapID {
			return nil, "", invalid
		}
		if confirm && target.PlatePending {
			if err := tx.Model(target).Update("plate_pending", false).Error; err != nil {
				return nil, "", err
			}
		}
		result.Confirmed = confirm || !target.PlatePending
		return &result, "", nil
	}
	if confirm || target.PlatePending || latest.Version != *p.Expected {
		return nil, "", invalid
	}
	var used int64
	if err := tx.Table("member_plate_receipts").Where("member_id=? AND request_id=?", target.MemberID, p.RequestID).Count(&used).Error; err != nil {
		return nil, "", err
	}
	if used != 0 {
		return nil, "", invalid
	}
	return nil, hash, nil
}

func (b limitWaterRequest) finishPlate(tx *gorm.DB, target *accountMoneyRow, hash string) (*plateResult, error) {
	p := b.Plate
	result := &plateResult{MemberID: target.MemberID, Account: b.Account, GameID: b.GameID, Handicap: p.Handicap, RequestID: p.RequestID, Version: *p.Expected + 1, Items: b.Items}
	raw, err := json.Marshal(result)
	if err != nil {
		return nil, err
	}
	update := tx.Model(target).Updates(map[string]any{"handicap_id": p.Handicap, "plate_pending": true})
	if update.Error != nil {
		return nil, update.Error
	}
	if update.RowsAffected != 1 {
		return nil, fmt.Errorf("盘口同步：账户更新失败")
	}
	err = tx.Exec("INSERT INTO member_plate_receipts(member_id,version,request_id,request_hash,result) VALUES(?,?,?,?,?::jsonb)", target.MemberID, result.Version, p.RequestID, hash, string(raw)).Error
	return result, err
}

func mergePlateCells(tx *gorm.DB, mid int64, gid, hid int, item *limitWaterItem) error {
	cells := map[int]limitWaterWaterItem{}
	for _, w := range item.Water {
		if _, dup := cells[w.HandicapID]; dup {
			return fmt.Errorf("盘口同步：重复格")
		}
		cells[w.HandicapID] = w
	}
	if _, ok := cells[hid]; !ok {
		return fmt.Errorf("盘口同步：缺选中格")
	}
	var saved []AccountWater
	if err := tx.Where("member_id=? AND game_id=? AND setting_market_id=?", mid, gid, item.SettingMarketID).Find(&saved).Error; err != nil {
		return err
	}
	for _, w := range saved {
		if w.HandicapID != hid {
			cells[w.HandicapID] = limitWaterWaterItem{w.HandicapID, w.WaterRate}
		}
	}
	item.Water = nil
	for h := 1; h <= 9; h++ {
		w, ok := cells[h]
		if !ok {
			return fmt.Errorf("盘口同步：玩法 %d 缺盘口 %d 旧格", item.SettingMarketID, h)
		}
		item.Water = append(item.Water, w)
	}
	return nil
}
