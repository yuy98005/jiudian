package report

import (
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
)

type bridgeIssuerRoutingStub struct {
	issuers []string
}

func (s *bridgeIssuerRoutingStub) ParseToken(token string) (int64, bool) { return 0, false }

func (s *bridgeIssuerRoutingStub) ParseBridgeFor(value, secret string, issuers ...string) (int64, string, bool) {
	s.issuers = append([]string(nil), issuers...)
	allows := func(want string) bool {
		for _, issuer := range issuers {
			if issuer == want {
				return true
			}
		}
		return false
	}
	switch value {
	case "member-cookie":
		if allows("member") {
			return 123, "member", true
		}
	case "agent-cookie":
		if allows("agent") {
			return 456, "agent", true
		}
	case "admin-cookie":
		if allows("admin") {
			return 0, "", true
		}
	}
	return 0, "", false
}

func bridgeCookieContext(value string) *gin.Context {
	ctx, _ := gin.CreateTestContext(httptest.NewRecorder())
	req := httptest.NewRequest(http.MethodGet, "/Report/GetReportLimitDays", nil)
	req.AddCookie(&http.Cookie{Name: "daxin_go_session", Value: value})
	ctx.Request = req
	return ctx
}

func hasIssuer(issuers []string, want string) bool {
	for _, issuer := range issuers {
		if issuer == want {
			return true
		}
	}
	return false
}

func TestReportBridgeRoutesOnlyAdminAndAgentIssuers(t *testing.T) {
	gin.SetMode(gin.TestMode)
	parser := &bridgeIssuerRoutingStub{}
	handler := NewHandler(nil, parser, "", "bridge-secret")

	if id, _, ok := handler.session(bridgeCookieContext("admin-cookie")); !ok || id != 0 {
		t.Fatalf("admin bridge cookie rejected: id=%d ok=%v", id, ok)
	}
	if id, _, ok := handler.session(bridgeCookieContext("agent-cookie")); !ok || id != 456 {
		t.Fatalf("agent bridge cookie rejected: id=%d ok=%v", id, ok)
	}
	if _, _, ok := handler.session(bridgeCookieContext("member-cookie")); ok {
		t.Fatal("member bridge cookie accepted by report route")
	}
	if !hasIssuer(parser.issuers, "admin") || !hasIssuer(parser.issuers, "agent") || hasIssuer(parser.issuers, "member") {
		t.Fatalf("report route requested wrong bridge issuers: %v", parser.issuers)
	}
}

func TestGetLedgerSummaryRouteRegistered(t *testing.T) {
	gin.SetMode(gin.TestMode)
	r := gin.New()
	NewHandler(NewService(nil), &bridgeIssuerRoutingStub{}, "", "bridge-secret").RegisterRoutes(r)
	req := httptest.NewRequest(http.MethodGet, "/Report/GetLedgerSummary?reportType=1&settleStatus=1&gameIds=2001", nil)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	if w.Code != http.StatusUnauthorized {
		t.Fatalf("GET /Report/GetLedgerSummary = %d, want 401 without a session (404 means the route is still missing)", w.Code)
	}
}

func TestParseQuerySettleStatusZeroIsExplicitUnsettled(t *testing.T) {
	gin.SetMode(gin.TestMode)
	cases := []struct {
		raw        string
		status     int
		reportType int
	}{
		{"/Report/GetReportSummary", 1, 0},
		{"/Report/GetReportSummary?settleStatus=0", 0, 0},
		{"/Report/GetReportSummary?settleStatus=1", 1, 0},
		{"/Report/GetReportSummary?settleStatus=", 1, 0},
		{"/Report/GetReportSummary?settleStatus=2", 2, 0},
		{"/Report/GetReportSummary?reportType=3&settleStatus=0", 0, 3},
	}
	for _, tc := range cases {
		c, _ := gin.CreateTestContext(httptest.NewRecorder())
		c.Request = httptest.NewRequest(http.MethodGet, tc.raw, nil)
		q := parseQuery(c)
		if q.SettleStatus != tc.status || q.ReportType != tc.reportType {
			t.Errorf("%s status/type = %d/%d, want %d/%d", tc.raw, q.SettleStatus, q.ReportType, tc.status, tc.reportType)
		}
	}
	c, _ := gin.CreateTestContext(httptest.NewRecorder())
	c.Request = httptest.NewRequest(http.MethodGet, "/Report/GetLedgerSummary?marketcategoryid=2011&betno=0&settleStatus=0&reportType=1", nil)
	q := parseQuery(c)
	if q.MarketCategoryID != 2011 || q.BetNo != 0 || q.SettleStatus != 0 || q.ReportType != 1 {
		t.Fatalf("ledger query = category %d bet %d status %d type %d", q.MarketCategoryID, q.BetNo, q.SettleStatus, q.ReportType)
	}
}
