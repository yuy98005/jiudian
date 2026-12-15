package draw

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"
)

// 大信游戏 → 用户指定第三方开奖站（web01/m01.cc138008.com）开奖代码。
// 映射来自 2026-12-09 有头浏览器实际加载的 /kaijiang/base_info.json。
var officialCodes = map[int]string{
	2001: "ygsc",   // 英国赛车
	2002: "jssc",   // 英国极速赛车
	2003: "ygft",   // 英国飞艇
	2102: "ygssc",  // 英国时时彩
	2103: "jsssc",  // 英国极速时时彩
	2202: "ygklc",  // 英国快乐彩
	2203: "jsklsf", // 英国极速快乐彩
	2300: "ygks",   // 英国快三
	2301: "jsks",   // 英国极速快三
}

type OfficialNotReadyError struct {
	PeriodNo string
	Latest   string
}

func (e *OfficialNotReadyError) Error() string {
	return fmt.Sprintf("official result for period %s not ready (latest %s)", e.PeriodNo, e.Latest)
}

// OfficialDrawSource 拉取第三方最新开奖。它只负责结果；期号节奏仍以本地蓝本为准。
type OfficialDrawSource struct {
	baseURL     string
	local       *LocalDrawSource
	client      *http.Client
	mu          sync.Mutex
	lastAttempt map[int]time.Time
	latest      map[int]Result
	minInterval time.Duration
	now         func() time.Time
}

func NewOfficial(baseURL string, local *LocalDrawSource, proxyURLs ...string) *OfficialDrawSource {
	if local == nil {
		local = NewLocal()
	}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	if len(proxyURLs) > 0 && proxyURLs[0] != "" {
		proxyURL, err := url.Parse(proxyURLs[0])
		if err == nil {
			transport.Proxy = http.ProxyURL(proxyURL)
		}
	}
	return &OfficialDrawSource{
		baseURL:     strings.TrimRight(baseURL, "/"),
		local:       local,
		client:      &http.Client{Timeout: 5 * time.Second, Transport: transport},
		lastAttempt: make(map[int]time.Time),
		latest:      make(map[int]Result),
		minInterval: 1500 * time.Millisecond,
		now:         time.Now,
	}
}

func (s *OfficialDrawSource) Name() string { return "official" }

func (s *OfficialDrawSource) CurrentPeriod(ctx context.Context, gameID int) (*Period, error) {
	return s.local.CurrentPeriod(ctx, gameID)
}

type officialPayload struct {
	Issue    string   `json:"issue"`
	DrawCode string   `json:"draw_code"`
	DrawTime string   `json:"draw_time"`
	Name     string   `json:"name"`
	Code     []string `json:"code"`
}

func parseOfficialNumbers(payload officialPayload) ([]int, error) {
	parts := payload.Code
	if len(parts) == 0 && payload.DrawCode != "" {
		parts = strings.Split(payload.DrawCode, ",")
	}
	nums := make([]int, 0, len(parts))
	for _, part := range parts {
		n, err := strconv.Atoi(strings.TrimSpace(part))
		if err != nil {
			return nil, fmt.Errorf("invalid official number %q", part)
		}
		nums = append(nums, n)
	}
	return nums, nil
}

func validateOfficialNumbers(gameID int, nums []int) error {
	gameType, ok := GameType(gameID)
	if !ok {
		return fmt.Errorf("unknown game %d", gameID)
	}
	wantLen := map[int]int{1: 10, 2: 5, 3: 8, 4: 3}[gameType]
	if len(nums) != wantLen {
		return fmt.Errorf("official number count=%d want %d", len(nums), wantLen)
	}
	for _, n := range nums {
		switch gameType {
		case 1:
			if n < 1 || n > 10 {
				return fmt.Errorf("racing number out of range: %d", n)
			}
		case 2:
			if n < 0 || n > 9 {
				return fmt.Errorf("ssc number out of range: %d", n)
			}
		case 3:
			if n < 1 || n > 20 {
				return fmt.Errorf("happy number out of range: %d", n)
			}
		case 4:
			if n < 1 || n > 6 {
				return fmt.Errorf("k3 number out of range: %d", n)
			}
		}
	}
	if gameType == 1 || gameType == 3 {
		seen := map[int]bool{}
		for _, n := range nums {
			if seen[n] {
				return fmt.Errorf("duplicate official number %d", n)
			}
			seen[n] = true
		}
	}
	return nil
}

// ValidateResultNumbers checks a captured result's number formats, not its provenance.
func ValidateResultNumbers(result Result) error {
	if err := validateOfficialNumbers(result.GameID, result.Numbers); err != nil {
		return err
	}
	if result.Codes != formatCodes(result.Numbers) {
		return fmt.Errorf("draw codes do not match draw numbers")
	}
	return nil
}

func (s *OfficialDrawSource) FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	code, ok := officialCodes[gameID]
	if !ok {
		return nil, fmt.Errorf("unknown game %d", gameID)
	}
	if err := validatePeriodNo(gameID, periodNo); err != nil {
		return nil, err
	}

	// Preserve the per-game request interval even when an older period consumed the slot.
	s.mu.Lock()
	last := s.lastAttempt[gameID]
	attempt := s.now()
	if attempt.Sub(last) < s.minInterval {
		cached, ok := s.latest[gameID]
		s.mu.Unlock()
		if ok && cached.PeriodNo == periodNo {
			cached.Numbers = append([]int(nil), cached.Numbers...)
			return &cached, nil
		}
		return nil, &OfficialNotReadyError{PeriodNo: periodNo, Latest: "rate-limited"}
	}
	s.lastAttempt[gameID] = attempt
	delete(s.latest, gameID)
	s.mu.Unlock()

	endpoint, err := url.Parse(s.baseURL + "/kaijiang/" + code + ".json")
	if err != nil {
		return nil, err
	}
	query := endpoint.Query()
	query.Set("v", strconv.FormatInt(s.now().UnixMilli(), 10))
	endpoint.RawQuery = query.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint.String(), nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150 Safari/537.36")
	req.Header.Set("Referer", s.baseURL+"/")
	req.Header.Set("Accept", "application/json,text/plain,*/*")

	resp, err := s.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1024))
		return nil, fmt.Errorf("official http status %d", resp.StatusCode)
	}
	var payload officialPayload
	if err := json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&payload); err != nil {
		return nil, fmt.Errorf("official decode: %w", err)
	}
	latest, latestErr := officialLatestResult(gameID, payload)
	if latestErr == nil {
		s.mu.Lock()
		if s.lastAttempt[gameID].Equal(attempt) {
			cached := *latest
			cached.Numbers = append([]int(nil), latest.Numbers...)
			s.latest[gameID] = cached
		}
		s.mu.Unlock()
	}
	if payload.Issue != periodNo {
		// 最新期不匹配：尝试历史接口补取旧期（旧期漏拿时可补，不本地生成）。
		if hist, herr := s.fetchHistoryResult(ctx, gameID, periodNo); herr == nil {
			return hist, nil
		}
		return nil, &OfficialNotReadyError{PeriodNo: periodNo, Latest: payload.Issue}
	}
	return latest, latestErr
}

func officialLatestResult(gameID int, payload officialPayload) (*Result, error) {
	drawTS, err := PeriodDrawUnix(gameID, payload.Issue)
	if err != nil {
		return nil, err
	}
	nums, err := parseOfficialNumbers(payload)
	if err != nil {
		return nil, err
	}
	if err := validateOfficialNumbers(gameID, nums); err != nil {
		return nil, err
	}
	return &Result{
		GameID:   gameID,
		PeriodNo: payload.Issue,
		Codes:    formatCodes(nums),
		Numbers:  nums,
		DrawTime: time.Unix(drawTS, 0),
		Source:   "official",
	}, nil
}

// officialHistoryPayload 第三方历史开奖列表：/kaijiang/history/{code}.json。
// pc_issue 形如 ["20261210300期", "15:01:12"]，按 periodNo 匹配补取旧期。
type officialHistoryPayload struct {
	Data struct {
		List []struct {
			DrawCode string   `json:"draw_code"`
			Code     []string `json:"code"`
			PCIssue  []string `json:"pc_issue"`
		} `json:"list"`
	} `json:"data"`
}

// fetchHistoryResult 从第三方历史接口补取指定期号，避免旧期漏拿后只能待结算。
func (s *OfficialDrawSource) fetchHistoryResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	code, ok := officialCodes[gameID]
	if !ok {
		return nil, fmt.Errorf("unknown game %d", gameID)
	}
	endpoint, err := url.Parse(s.baseURL + "/kaijiang/history/" + code + ".json")
	if err != nil {
		return nil, err
	}
	query := endpoint.Query()
	query.Set("v", strconv.FormatInt(s.now().UnixMilli(), 10))
	endpoint.RawQuery = query.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint.String(), nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150 Safari/537.36")
	req.Header.Set("Referer", s.baseURL+"/")
	req.Header.Set("Accept", "application/json,text/plain,*/*")
	resp, err := s.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1024))
		return nil, fmt.Errorf("official history http status %d", resp.StatusCode)
	}
	var payload officialHistoryPayload
	if err := json.NewDecoder(io.LimitReader(resp.Body, 4<<20)).Decode(&payload); err != nil {
		return nil, fmt.Errorf("official history decode: %w", err)
	}
	want := periodNo + "期"
	for _, row := range payload.Data.List {
		if len(row.PCIssue) == 0 || strings.TrimSpace(row.PCIssue[0]) != want {
			continue
		}
		nums, err := parseOfficialNumbers(officialPayload{DrawCode: row.DrawCode, Code: row.Code})
		if err != nil {
			return nil, err
		}
		if err := validateOfficialNumbers(gameID, nums); err != nil {
			return nil, err
		}
		drawTS, _ := PeriodDrawUnix(gameID, periodNo)
		return &Result{
			GameID:   gameID,
			PeriodNo: periodNo,
			Codes:    formatCodes(nums),
			Numbers:  nums,
			DrawTime: time.Unix(drawTS, 0),
			Source:   "official_history",
		}, nil
	}
	return nil, &OfficialNotReadyError{PeriodNo: periodNo, Latest: "history-miss"}
}

// AutoDrawSource 优先 official；开奖后 grace 期内第三方未出号则继续重试，
// 超过 grace 才回退 local，保证开发环境不被第三方 Cloudflare/网络故障卡死。
type AutoDrawSource struct {
	official *OfficialDrawSource
	local    *LocalDrawSource
	grace    time.Duration
	now      func() time.Time
}

func NewAutoDrawSource(official *OfficialDrawSource, local *LocalDrawSource, grace time.Duration) *AutoDrawSource {
	if grace <= 0 {
		grace = 20 * time.Second
	}
	return &AutoDrawSource{official: official, local: local, grace: grace, now: time.Now}
}

func (s *AutoDrawSource) Name() string { return "auto" }

func (s *AutoDrawSource) CurrentPeriod(ctx context.Context, gameID int) (*Period, error) {
	return s.local.CurrentPeriod(ctx, gameID)
}

func (s *AutoDrawSource) FetchResult(ctx context.Context, gameID int, periodNo string) (*Result, error) {
	result, err := s.official.FetchResult(ctx, gameID, periodNo)
	if err == nil {
		return result, nil
	}
	drawTS, drawErr := PeriodDrawUnix(gameID, periodNo)
	if drawErr == nil && s.now().Unix() >= drawTS+int64(s.grace/time.Second) {
		return s.local.FetchResult(ctx, gameID, periodNo)
	}
	return nil, err
}
