package draw

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func testOfficialServer(t *testing.T, body string, status int) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/kaijiang/ygsc.json" {
			http.NotFound(w, r)
			return
		}
		w.WriteHeader(status)
		_, _ = w.Write([]byte(body))
	}))
}

func TestOfficialFetchResultParsesAndValidates(t *testing.T) {
	body := `{"issue":"20261209408","draw_code":"10,1,2,4,9,3,6,8,7,5","draw_time":"2026-12-09 20:25:12","name":"英国赛车"}`
	server := testOfficialServer(t, body, http.StatusOK)
	defer server.Close()
	source := NewOfficial(server.URL, NewLocal())
	source.client = server.Client()
	source.minInterval = 0

	result, err := source.FetchResult(context.Background(), 2001, "20261209408")
	if err != nil {
		t.Fatalf("fetch: %v", err)
	}
	if result.Codes != "10,01,02,04,09,03,06,08,07,05" {
		t.Fatalf("codes=%q", result.Codes)
	}
	if len(result.Numbers) != 10 || result.Numbers[0] != 10 || result.Numbers[1] != 1 {
		t.Fatalf("numbers=%v", result.Numbers)
	}
	if result.Source != "official" {
		t.Fatalf("source=%q", result.Source)
	}
}

func TestOfficialMismatchMeansNotReady(t *testing.T) {
	body := `{"issue":"20261209407","draw_code":"01,02,03,04,05,06,07,08,09,10"}`
	server := testOfficialServer(t, body, http.StatusOK)
	defer server.Close()
	source := NewOfficial(server.URL, NewLocal())
	source.client = server.Client()
	source.minInterval = 0

	_, err := source.FetchResult(context.Background(), 2001, "20261209408")
	var notReady *OfficialNotReadyError
	if !errors.As(err, &notReady) {
		t.Fatalf("err=%T %v, want OfficialNotReadyError", err, err)
	}
}

func TestAutoFallsBackToLocalOnlyAfterGrace(t *testing.T) {
	body := `{"issue":"19990101001","draw_code":"01,02,03,04,05,06,07,08,09,10"}`
	server := testOfficialServer(t, body, http.StatusOK)
	defer server.Close()
	official := NewOfficial(server.URL, NewLocal())
	official.client = server.Client()
	official.minInterval = 0
	auto := NewAutoDrawSource(official, NewLocal(), time.Second)
	auto.now = func() time.Time { return time.Date(2020, 1, 2, 0, 0, 0, 0, time.Local) }

	result, err := auto.FetchResult(context.Background(), 2001, "20200101001")
	if err != nil {
		t.Fatalf("auto fetch: %v", err)
	}
	if result.Source != "local" {
		t.Fatalf("source=%q want local fallback", result.Source)
	}
}

func TestOfficialHistoryBackfill(t *testing.T) {
	latest := `{"issue":"20261209410","draw_code":"10,1,2,4,9,3,6,8,7,5"}`
	history := `{"data":{"list":[
		{"draw_code":"10,1,2,4,9,3,6,8,7,5","pc_issue":["20261209410期","20:25:12"]},
		{"draw_code":"1,2,3,4,5,6,7,8,9,10","pc_issue":["20261209409期","20:22:12"]}
	]}}`
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/kaijiang/ygsc.json":
			_, _ = w.Write([]byte(latest))
		case "/kaijiang/history/ygsc.json":
			_, _ = w.Write([]byte(history))
		default:
			http.NotFound(w, r)
		}
	}))
	defer server.Close()
	source := NewOfficial(server.URL, NewLocal())
	source.client = server.Client()
	source.minInterval = 0

	// 最新期是 410，请求旧期 409，应从历史接口补取。
	result, err := source.FetchResult(context.Background(), 2001, "20261209409")
	if err != nil {
		t.Fatalf("history backfill: %v", err)
	}
	if result.Source != "official_history" {
		t.Fatalf("source=%q, want official_history", result.Source)
	}
	if result.Codes != "01,02,03,04,05,06,07,08,09,10" {
		t.Fatalf("codes=%q", result.Codes)
	}
}

func TestOfficialHistoryMissStillNotReady(t *testing.T) {
	latest := `{"issue":"20261209410","draw_code":"10,1,2,4,9,3,6,8,7,5"}`
	history := `{"data":{"list":[{"draw_code":"10,1,2,4,9,3,6,8,7,5","pc_issue":["20261209410期","20:25:12"]}]}}`
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/kaijiang/ygsc.json":
			_, _ = w.Write([]byte(latest))
		case "/kaijiang/history/ygsc.json":
			_, _ = w.Write([]byte(history))
		default:
			http.NotFound(w, r)
		}
	}))
	defer server.Close()
	source := NewOfficial(server.URL, NewLocal())
	source.client = server.Client()
	source.minInterval = 0

	_, err := source.FetchResult(context.Background(), 2001, "20261209400")
	var notReady *OfficialNotReadyError
	if !errors.As(err, &notReady) {
		t.Fatalf("err=%T %v, want OfficialNotReadyError", err, err)
	}
}

func TestOfficialHistoryMissOnlyCachesValidLatestForExactPeriod(t *testing.T) {
	for _, tc := range []struct {
		name  string
		codes string
		valid bool
	}{
		{"valid", "10,1,2,4,9,3,6,8,7,5", true},
		{"duplicate ball", "10,1,2,4,9,3,6,8,7,7", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			server := testOfficialServer(t, `{"issue":"20261209410","draw_code":"`+tc.codes+`"}`, http.StatusOK)
			defer server.Close()
			source := NewOfficial(server.URL, NewLocal())
			fixed := time.Now()
			source.now = func() time.Time { return fixed }
			ctx := context.Background()
			for _, period := range []string{"20261209409", "20261209408"} {
				r, err := source.FetchResult(ctx, 2001, period)
				var notReady *OfficialNotReadyError
				if r != nil || !errors.As(err, &notReady) {
					t.Fatalf("unexpected result for %s: %+v %v", period, r, err)
				}
			}
			r, err := source.FetchResult(ctx, 2001, "20261209410")
			if !tc.valid {
				if r != nil || err == nil {
					t.Fatalf("cached invalid result: %+v %v", r, err)
				}
				return
			}
			if err != nil || r == nil || r.PeriodNo != "20261209410" || r.Numbers[0] != 10 {
				t.Fatalf("latest lookup inside throttle: %+v %v", r, err)
			}
			r.Numbers[0] = 99
			r, err = source.FetchResult(ctx, 2001, "20261209410")
			if err != nil || r == nil || r.Numbers[0] != 10 {
				t.Fatalf("caller altered cached numbers: %+v %v", r, err)
			}
		})
	}
}
