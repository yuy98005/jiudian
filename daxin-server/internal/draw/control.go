package draw

import (
	"context"
	"errors"
	"time"

	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

type GameControl struct {
	GameID    int       `gorm:"column:game_id;primaryKey" json:"GameId"`
	IsOpen    bool      `gorm:"column:is_open" json:"IsOpen"`
	UpdatedBy string    `gorm:"column:updated_by" json:"UpdatedBy"`
	Reason    string    `gorm:"column:reason" json:"Reason"`
	UpdatedAt time.Time `gorm:"column:updated_at" json:"UpdatedAt"`
}

func (GameControl) TableName() string { return "game_controls" }

type GormControlStore struct{ db *gorm.DB }

func NewGormControlStore(db *gorm.DB) *GormControlStore { return &GormControlStore{db: db} }

func (s *GormControlStore) Get(ctx context.Context, gameID int) (*GameControl, error) {
	var row GameControl
	err := s.db.WithContext(ctx).Where("game_id = ?", gameID).First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return &GameControl{GameID: gameID, IsOpen: true}, nil
	}
	if err != nil {
		return nil, err
	}
	return &row, nil
}

func (s *GormControlStore) Set(ctx context.Context, gameID int, open bool, actor string, reason string) (*GameControl, error) {
	row := GameControl{GameID: gameID, IsOpen: open, UpdatedBy: actor, Reason: reason, UpdatedAt: time.Now()}
	err := s.db.WithContext(ctx).Clauses(clause.OnConflict{
		Columns:   []clause.Column{{Name: "game_id"}},
		DoUpdates: clause.AssignmentColumns([]string{"is_open", "updated_by", "reason", "updated_at"}),
	}).Create(&row).Error
	if err != nil {
		return nil, err
	}
	return &row, nil
}

// ControlCommand 进入 scheduler actor 单线程串行执行，避免开收盘写竞争。
type ControlCommand struct {
	GameID int
	Open   bool
	Actor  string
	Reason string
	Reply  chan error
}

type ControlStore interface {
	Get(ctx context.Context, gameID int) (*GameControl, error)
	Set(ctx context.Context, gameID int, open bool, actor string, reason string) (*GameControl, error)
}
