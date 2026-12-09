package draw

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
)

func drawTestRouter(now time.Time) *gin.Engine {
	gin.SetMode(gin.TestMode)
	r := gin.New()
	NewHandler(serviceAt(newMemoryResultStore(), now)).RegisterRoutes(r)
	return r
}

func performDrawRequest(router http.Handler, path string) (int, map[string]any) {
	recorder := httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodGet, path, nil)
	router.ServeHTTP(recorder, req)
	var body map[string]any
	if err := json.Unmarshal(recorder.Body.Bytes(), &body); err != nil {
		panic(err)
	}
	return recorder.Code, body
}

func TestHTTPDrawCurrentIncludesPreviousAndCountdowns(t *testing.T) {
	router := drawTestRouter(time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local))
	code, body := performDrawRequest(router, "/api/draw/current?game_id=2001")
	if code != http.StatusOK || body["Status"].(float64) != 1 {
		t.Fatalf("code=%d body=%v", code, body)
	}
	data := body["Data"].(map[string]any)
	if data["PeriodNo"] == "" || data["PrevNo"] == "" || data["DrawCd"].(float64) < 0 {
		t.Fatalf("bad current data: %v", data)
	}
}

func TestHTTPDrawResultSuccessAndUndrawnBoundary(t *testing.T) {
	now := time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local)
	router := drawTestRouter(now)
	code, body := performDrawRequest(router, "/api/draw/result?game_id=2001&period_no=20261209001")
	if code != http.StatusOK || body["Status"].(float64) != 1 {
		t.Fatalf("code=%d body=%v", code, body)
	}
	data := body["Data"].(map[string]any)
	if data["Codes"] != "09,01,07,05,08,10,03,02,06,04" || data["Source"] != "local" {
		t.Fatalf("bad result data: %v", data)
	}

	current, err := serviceAt(newMemoryResultStore(), now).CurrentPeriod(context.Background(), 2001)
	if err != nil {
		t.Fatal(err)
	}
	code, body = performDrawRequest(router, "/api/draw/result?game_id=2001&period_no="+current.PeriodNo)
	if code != http.StatusOK || body["Status"].(float64) != 0 {
		t.Fatalf("undrawn code=%d body=%v", code, body)
	}
}

func TestHTTPDrawResultRejectsInvalidInput(t *testing.T) {
	router := drawTestRouter(time.Date(2026, 12, 9, 20, 0, 0, 0, time.Local))
	for _, path := range []string{
		"/api/draw/result?game_id=abc",
		"/api/draw/result?game_id=2999&period_no=20261209001",
		"/api/draw/result?game_id=2001&period_no=20261209481",
	} {
		code, body := performDrawRequest(router, path)
		if code != http.StatusBadRequest || body["Status"].(float64) != 0 {
			t.Fatalf("%s code=%d body=%v", path, code, body)
		}
	}
}
