package monitor

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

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
	case "admin-cookie":
		if allows("admin") {
			return 0, "", true
		}
	}
	return 0, "", false
}

func bridgeCookieContext(value string) *gin.Context {
	ctx, _ := gin.CreateTestContext(httptest.NewRecorder())
	req := httptest.NewRequest(http.MethodGet, "/Monitor/GetPageInit", nil)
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

func TestMonitorBridgeRoutesOnlyAdminAndAgentIssuers(t *testing.T) {
	gin.SetMode(gin.TestMode)
	parser := &bridgeIssuerRoutingStub{}
	handler := NewHandler(nil, parser, "", "bridge-secret")

	viewer, admin, ok := handler.viewer(bridgeCookieContext("admin-cookie"))
	if !ok || !admin || viewer.Level != 0 {
		t.Fatalf("admin bridge cookie rejected: viewer=%+v admin=%v ok=%v", viewer, admin, ok)
	}
	if _, _, ok := handler.viewer(bridgeCookieContext("member-cookie")); ok {
		t.Fatal("member bridge cookie accepted by monitor route")
	}
	if !hasIssuer(parser.issuers, "admin") || !hasIssuer(parser.issuers, "agent") || hasIssuer(parser.issuers, "member") {
		t.Fatalf("monitor route requested wrong bridge issuers: %v", parser.issuers)
	}
}

func TestMonitorDayRangeUsesShanghaiDate(t *testing.T) {
	from, to := monitorDayRange(time.Date(2026, 1, 1, 16, 30, 0, 0, time.UTC))
	wantFrom := time.Date(2026, 1, 1, 16, 0, 0, 0, time.UTC)
	wantTo := time.Date(2026, 1, 2, 16, 0, 0, 0, time.UTC)
	if !from.Equal(wantFrom) || !to.Equal(wantTo) {
		t.Fatalf("range=%s..%s want Shanghai day %s..%s", from, to, wantFrom, wantTo)
	}
}
