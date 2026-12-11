package monitor

import (
	"context"
	"strconv"
	"strings"
)

const kenoMissLookback = 60

func (s *Service) setKenoDrawData(ctx context.Context, data *PageData, gameID int) error {
	var rows []struct {
		PeriodNo   string
		DrawResult string
	}
	if err := s.db.WithContext(ctx).Raw(`SELECT period_no, draw_result FROM draws
		WHERE game_id = ? AND status = 1 AND draw_result <> ''
		ORDER BY period_no DESC LIMIT ?`, gameID, kenoMissLookback).Scan(&rows).Error; err != nil {
		return err
	}

	// MissData is keyed by number (1-20), not by draw position (1-8).
	var misses [20]int
	var seen [20]bool
	valid := 0
	for _, row := range rows {
		nums := parseKenoDraw(row.DrawResult)
		if nums == nil {
			continue
		}
		if valid == 0 {
			period := atoi64(row.PeriodNo)
			data.PrevPeriod = &PeriodInfo{
				PeriodNo: period, PeriodStatus: 4, IsClosed: true, IsSettled: true, DrawNumber: nums,
			}
			data.MainData.LastDrawPeriodNo = period
		}
		for _, n := range nums {
			seen[n-1] = true
		}
		for i, hit := range seen {
			if !hit {
				misses[i]++
			}
		}
		valid++
	}
	if valid > 0 {
		data.MissData = misses[:]
	}
	return nil
}

func parseKenoDraw(raw string) []int {
	parts := strings.Split(raw, ",")
	if len(parts) != 8 {
		return nil
	}
	nums := make([]int, 0, len(parts))
	var seen [20]bool
	for _, part := range parts {
		n, err := strconv.Atoi(strings.TrimSpace(part))
		if err != nil || n < 1 || n > len(seen) || seen[n-1] {
			return nil
		}
		seen[n-1] = true
		nums = append(nums, n)
	}
	return nums
}
