package draw

import (
	"context"
	"errors"
	"strconv"
	"strings"
	"time"

	"gorm.io/gorm"
)

// ResultStore 是开奖结果持久化边界；local/official/manual 来源都必须落同一张 draws 表。
// 已定判断读写两侧必须一致：只有 status=1 且号码非空的行才算已定结果——
// 这正是 SaveResult 不可覆盖红线的补集。status<>1 的行即使恰好带有非空号码
// （未开状态的脏数据/半成品写入）也不算结果，读取视同缺失，允许官方取号补正。
type ResultStore interface {
	FindResult(ctx context.Context, gameID int, periodNo string) (*Result, error)
	SaveResult(ctx context.Context, result *Result) error
}

type drawRow struct {
	ID         uint64    `gorm:"column:id;primaryKey"`
	GameID     int       `gorm:"column:game_id"`
	PeriodNo   string    `gorm:"column:period_no"`
	DrawResult string    `gorm:"column:draw_result"`
	Status     int16     `gorm:"column:status"`
	DrawTime   time.Time `gorm:"column:draw_time"`
	Source     string    `gorm:"column:source"`
	CreatedAt  time.Time `gorm:"column:created_at"`
	UpdatedAt  time.Time `gorm:"column:updated_at"`
}

func (drawRow) TableName() string { return "draws" }

type GormResultStore struct {
	db *gorm.DB
}

func NewGormResultStore(db *gorm.DB) *GormResultStore {
	return &GormResultStore{db: db}
}

func parseCodes(codes string) []int {
	if strings.TrimSpace(codes) == "" {
		return nil
	}
	parts := strings.Split(codes, ",")
	nums := make([]int, 0, len(parts))
	for _, part := range parts {
		n, err := strconv.Atoi(strings.TrimSpace(part))
		if err != nil {
			return nil
		}
		nums = append(nums, n)
	}
	return nums
}

func (s *GormResultStore) FindResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	var row drawRow
	err := s.db.WithContext(ctx).
		Where("game_id = ? AND period_no = ? AND status = 1 AND draw_result <> ''", gameID, periodNo).
		First(&row).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &Result{
		GameID:   row.GameID,
		PeriodNo: row.PeriodNo,
		Codes:    row.DrawResult,
		Numbers:  parseCodes(row.DrawResult),
		DrawTime: row.DrawTime,
		Source:   row.Source,
	}, nil
}

func (s *GormResultStore) SaveResult(ctx context.Context, result *Result) error {
	// 开奖号码落库后不可覆盖；只有在占位行(status<>1 或空号码)存在时才补写。
	// 这条红线对 local/official/manual 都成立，避免并发或重试把已定开奖结果改掉。
	return s.db.WithContext(ctx).Exec(`INSERT INTO draws
		(game_id, period_no, draw_result, status, draw_time, source, updated_at)
		VALUES (?, ?, ?, 1, ?, ?, now())
		ON CONFLICT (game_id, period_no) DO UPDATE SET
			draw_result = EXCLUDED.draw_result,
			status = 1,
			draw_time = EXCLUDED.draw_time,
			source = EXCLUDED.source,
			updated_at = now()
		WHERE draws.draw_result = '' OR draws.status <> 1`,
		result.GameID, result.PeriodNo, result.Codes, result.DrawTime, result.Source,
	).Error
}
