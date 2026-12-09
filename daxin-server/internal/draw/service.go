package draw

import (
	"context"
	"errors"
	"fmt"
	"time"
)

var (
	ErrUnknownGame    = errors.New("unknown game")
	ErrInvalidPeriod  = errors.New("invalid period")
	ErrPeriodNotDrawn = errors.New("period not drawn")
)

// Service 是期号/开奖业务层：DrawSource 负责取号，ResultStore 负责唯一持久化。
// 任何端要开奖结果都必须经过这里，禁止各自生成号码。
type Service struct {
	source DrawSource
	store  ResultStore
	now    func() time.Time
}

func NewService(source DrawSource, store ResultStore) *Service {
	return &Service{source: source, store: store, now: time.Now}
}

func (s *Service) CurrentPeriod(ctx context.Context, gameID int) (*Period, error) {
	p, err := s.source.CurrentPeriod(ctx, gameID)
	if err != nil {
		return nil, fmt.Errorf("%w: %v", ErrUnknownGame, err)
	}
	return p, nil
}

// Result 返回某期开奖结果。期号省略时取当前期的上一期（最近已到期开奖）。
// 未到开奖时刻的期号绝不生成/泄露号码；已到期开奖结果优先读库，缺失时从来源取号并幂等落库。
func (s *Service) Result(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	if _, ok := gameCfgs[gameID]; !ok {
		return nil, fmt.Errorf("%w: %d", ErrUnknownGame, gameID)
	}
	if periodNo == "" {
		p, err := s.CurrentPeriod(ctx, gameID)
		if err != nil {
			return nil, err
		}
		periodNo = p.PrevNo
	}
	if err := validatePeriodNo(gameID, periodNo); err != nil {
		return nil, fmt.Errorf("%w: %v", ErrInvalidPeriod, err)
	}
	drawTS, err := PeriodDrawUnix(gameID, periodNo)
	if err != nil {
		return nil, fmt.Errorf("%w: %v", ErrInvalidPeriod, err)
	}
	if s.now().Unix() < drawTS {
		return nil, ErrPeriodNotDrawn
	}

	if s.store != nil {
		stored, err := s.store.FindResult(ctx, gameID, periodNo)
		if err != nil {
			return nil, err
		}
		if stored != nil && stored.Codes != "" {
			return stored, nil
		}
	}

	result, err := s.source.FetchResult(ctx, gameID, periodNo)
	if err != nil {
		return nil, err
	}
	result.DrawTime = time.Unix(drawTS, 0)
	if result.Source == "" {
		result.Source = s.source.Name()
	}
	if s.store != nil {
		if err := s.store.SaveResult(ctx, result); err != nil {
			return nil, err
		}
	}
	return result, nil
}
