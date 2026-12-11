package monitor

import (
	"context"
	"fmt"
	"sort"
	"strconv"
	"strings"

	"daxin-server/internal/bet"
	"daxin-server/internal/draw"
)

const kenoMissLookback = 60

type DragonRun struct {
	BetNo   int    `json:"BetNo"`
	Name    string `json:"Name"`
	CountNo int    `json:"CountNo"`
}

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
	var consecutive [][]int
	nextPeriod := ""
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
		// A missing or invalid period must not join two otherwise matching runs.
		if valid == 0 || row.PeriodNo == nextPeriod {
			consecutive = append(consecutive, nums)
			nextPeriod, _ = draw.PreviousPeriodNo(gameID, row.PeriodNo)
		} else {
			nextPeriod = ""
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
	dragons := kenoDragonRuns(gameID, consecutive)
	data.DoubleDragonData = &dragons
	return nil
}

func kenoDragonRuns(gameID int, draws [][]int) []DragonRun {
	runs := make([]DragonRun, 0)
	addMarket := func(market int, label string, names [2]string) {
		for side, name := range names {
			betNo := market*100 + side + 1
			count := 0
			for _, nums := range draws {
				if bet.ResultForBet(gameID, betNo, nums) != bet.ResultWin {
					break
				}
				count++
			}
			if count >= 2 {
				runs = append(runs, DragonRun{BetNo: betNo, Name: label + " " + name, CountNo: count})
			}
		}
	}
	size, parity := [2]string{"大", "小"}, [2]string{"单", "双"}
	addMarket(4002, "总和", size)
	addMarket(4003, "总和", parity)
	addMarket(4006, "总尾", size)
	for i, ordinal := range []string{"一", "二", "三", "四", "五", "六", "七", "八"} {
		market := 4010 + i*10
		label := fmt.Sprintf("第%s球", ordinal)
		addMarket(market+2, label, size)
		addMarket(market+3, label, parity)
		if i < 4 {
			addMarket(market+4, label, [2]string{"龙", "虎"})
		}
		addMarket(market+6, label+" 尾数", size)
		addMarket(market+7, label+" 合数", parity)
	}
	sort.Slice(runs, func(i, j int) bool {
		if runs[i].CountNo != runs[j].CountNo {
			return runs[i].CountNo > runs[j].CountNo
		}
		return runs[i].BetNo < runs[j].BetNo
	})
	return runs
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
