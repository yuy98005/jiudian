package draw

import (
	"context"
	"crypto/md5"
	"encoding/hex"
	"fmt"
	"sort"
	"strconv"
	"strings"
	"time"
)

// gameCfg 与 shared/sim.py GAME_CONFIGS 一致（蓝本对齐）。
type gameCfg struct {
	Name            string
	GameType        int
	PeriodSeconds   int
	OpenPhase       int
	CloseBeforeDraw int
	PeriodDigits    int
	PeriodsPerDay   int
}

var drawLocation = func() *time.Location {
	loc, err := time.LoadLocation("Asia/Shanghai")
	if err != nil {
		return time.FixedZone("Asia/Shanghai", 8*60*60)
	}
	return loc
}()

var gameCfgs = map[int]gameCfg{
	2001: {"英国赛车", 1, 180, 70, 27, 3, 480},
	2002: {"英国极速赛车", 1, 75, -15, 16, 4, 1152},
	2003: {"英国飞艇", 1, 300, 190, 75, 3, 288},
	2102: {"英国时时彩", 2, 180, 10, 27, 3, 480},
	2103: {"英国极速时时彩", 2, 75, -45, 16, 4, 1152},
	2202: {"英国快乐彩", 3, 180, 10, 35, 3, 480},
	2203: {"英国极速快乐彩", 3, 75, -45, 22, 4, 1152},
	2300: {"英国快三", 4, 180, 10, 35, 3, 480},
	2301: {"英国极速快三", 4, 75, -45, 22, 4, 1152},
}

// LocalDrawSource 开发期本地期号源（与 sim 蓝本算法一致）。
type LocalDrawSource struct {
	now func() time.Time
}

func NewLocal() *LocalDrawSource { return &LocalDrawSource{now: time.Now} }

func (LocalDrawSource) Name() string { return "local" }

func (s *LocalDrawSource) currentTime() time.Time {
	if s.now != nil {
		return s.now()
	}
	return time.Now()
}

func floorDiv(a, b int64) int64 {
	q := a / b
	if a%b != 0 && (a < 0) != (b < 0) {
		q--
	}
	return q
}

func (s *LocalDrawSource) CurrentPeriod(ctx context.Context, gameID int) (*Period, error) {
	cfg, ok := gameCfgs[gameID]
	if !ok {
		return nil, fmt.Errorf("unknown game %d", gameID)
	}
	now := s.currentTime().In(drawLocation)
	dayStart := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, now.Location())
	secs := int64(cfg.PeriodSeconds)
	perDay := int64(cfg.PeriodsPerDay)
	// Python // 是向下取整；Go / 是向零取整。open_phase 附近必须 floorDiv，否则跨日边界会错位。
	rawIdx := floorDiv(now.Unix()-dayStart.Unix()-int64(cfg.OpenPhase), secs) + 1
	idx, dayOffset := rawIdx, dayStart
	for idx < 1 {
		idx += perDay
		dayOffset = time.Unix(dayOffset.Unix()-86400, 0).In(dayOffset.Location())
	}
	for idx > perDay {
		idx -= perDay
		dayOffset = time.Unix(dayOffset.Unix()+86400, 0).In(dayOffset.Location())
	}
	periodStart := dayOffset.Unix() + int64(cfg.OpenPhase) + (idx-1)*secs
	drawTS := periodStart + secs
	closeTS := drawTS - int64(cfg.CloseBeforeDraw)
	prevDay := dayOffset
	prevIdx := idx - 1
	if prevIdx < 1 {
		prevIdx = perDay
		prevDay = time.Unix(prevDay.Unix()-86400, 0).In(prevDay.Location())
	}
	return &Period{
		GameID:      gameID,
		PeriodNo:    fmt.Sprintf("%s%0*d", dayOffset.Format("20060102"), cfg.PeriodDigits, idx),
		PrevNo:      fmt.Sprintf("%s%0*d", prevDay.Format("20060102"), cfg.PeriodDigits, prevIdx),
		IsClosed:    now.Unix() >= closeTS,
		CloseCD:     int(max64(0, closeTS-now.Unix())),
		DrawCD:      int(max64(0, drawTS-now.Unix())),
		PeriodStart: periodStart,
		CloseTime:   closeTS,
		DrawTime:    drawTS,
	}, nil
}

func validatePeriodNo(gameID int, periodNo string) error {
	cfg, ok := gameCfgs[gameID]
	if !ok {
		return fmt.Errorf("unknown game %d", gameID)
	}
	if len(periodNo) != 8+cfg.PeriodDigits {
		return fmt.Errorf("invalid period %q for game %d", periodNo, gameID)
	}
	if _, err := time.ParseInLocation("20060102", periodNo[:8], drawLocation); err != nil {
		return fmt.Errorf("invalid period date %q", periodNo[:8])
	}
	idx, err := strconv.ParseInt(periodNo[8:], 10, 64)
	if err != nil || idx < 1 || idx > int64(cfg.PeriodsPerDay) {
		return fmt.Errorf("invalid period index in %q", periodNo)
	}
	return nil
}

// PeriodDrawUnix 将期号换算为该游戏开奖时间戳，公式与 sim.period_no_to_ts 一致。
func PeriodDrawUnix(gameID int, periodNo string) (int64, error) {
	if err := validatePeriodNo(gameID, periodNo); err != nil {
		return 0, err
	}
	cfg := gameCfgs[gameID]
	day, _ := time.ParseInLocation("20060102", periodNo[:8], drawLocation)
	idx, _ := strconv.ParseInt(periodNo[8:], 10, 64)
	return day.Unix() + int64(cfg.OpenPhase) + idx*int64(cfg.PeriodSeconds), nil
}

// PreviousPeriodNo returns the previous scheduled period, including across midnight.
func PreviousPeriodNo(gameID int, periodNo string) (string, error) {
	if err := validatePeriodNo(gameID, periodNo); err != nil {
		return "", err
	}
	cfg := gameCfgs[gameID]
	idx, _ := strconv.Atoi(periodNo[8:])
	if idx > 1 {
		return fmt.Sprintf("%s%0*d", periodNo[:8], cfg.PeriodDigits, idx-1), nil
	}
	day, _ := time.Parse("20060102", periodNo[:8])
	return fmt.Sprintf("%s%0*d", day.AddDate(0, 0, -1).Format("20060102"), cfg.PeriodDigits, cfg.PeriodsPerDay), nil
}

// GameType 返回游戏类型（1赛车/2时时彩/3快乐彩/4快三）。
func GameType(gameID int) (int, bool) {
	cfg, ok := gameCfgs[gameID]
	return cfg.GameType, ok
}

func GameName(gameID int) string {
	return gameCfgs[gameID].Name
}

// GameIDs 返回本地源支持的游戏清单（升序，供调度器遍历）。
func GameIDs() []int {
	ids := make([]int, 0, len(gameCfgs))
	for id := range gameCfgs {
		ids = append(ids, id)
	}
	sort.Ints(ids)
	return ids
}

func drawSeed(gameID int, periodNo string) uint64 {
	sum := md5.Sum([]byte(fmt.Sprintf("draw|%d|%s", gameID, periodNo)))
	hexText := hex.EncodeToString(sum[:])[:12]
	seed, _ := strconv.ParseUint(hexText, 16, 64)
	return seed
}

// deterministicDrawNumbers 移植 sim.draw_numbers：同一 game+period 永远得到同一组号码。
func deterministicDrawNumbers(gameID int, periodNo string) ([]int, error) {
	cfg, ok := gameCfgs[gameID]
	if !ok {
		return nil, fmt.Errorf("unknown game %d", gameID)
	}
	rng := newPythonRandom(drawSeed(gameID, periodNo))
	switch cfg.GameType {
	case 1: // 赛车/飞艇：1-10 不重复排列
		nums := make([]int, 10)
		for i := range nums {
			nums[i] = i + 1
		}
		rng.shuffle(nums)
		return nums, nil
	case 2: // 时时彩：5 个 0-9，可重复
		nums := make([]int, 5)
		for i := range nums {
			nums[i] = rng.randbelow(10)
		}
		return nums, nil
	case 3: // 快乐彩：1-20 取 8 个不重复
		nums := make([]int, 20)
		for i := range nums {
			nums[i] = i + 1
		}
		rng.shuffle(nums)
		return nums[:8], nil
	case 4: // 快三：3 个 1-6 骰子
		return []int{rng.randbelow(6) + 1, rng.randbelow(6) + 1, rng.randbelow(6) + 1}, nil
	default:
		return nil, fmt.Errorf("unknown game type %d for game %d", cfg.GameType, gameID)
	}
}

func formatCodes(nums []int) string {
	parts := make([]string, len(nums))
	for i, n := range nums {
		parts[i] = fmt.Sprintf("%02d", n)
	}
	return strings.Join(parts, ",")
}

func (LocalDrawSource) FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	if err := validatePeriodNo(gameID, periodNo); err != nil {
		return nil, err
	}
	nums, err := deterministicDrawNumbers(gameID, periodNo)
	if err != nil {
		return nil, err
	}
	drawTS, _ := PeriodDrawUnix(gameID, periodNo)
	return &Result{
		GameID:   gameID,
		PeriodNo: periodNo,
		Codes:    formatCodes(nums),
		Numbers:  nums,
		DrawTime: time.Unix(drawTS, 0),
		Source:   "local",
	}, nil
}

func max64(a, b int64) int64 {
	if a > b {
		return a
	}
	return b
}
