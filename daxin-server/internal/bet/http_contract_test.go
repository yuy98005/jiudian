package bet

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
)

func TestPlaceRequestAcceptsOriginalNumericPeriodAndStringMoney(t *testing.T) {
	var req PlaceRequest
	err := json.Unmarshal([]byte(`{"BetItems":[{"BetNo":100201,"Odds":1.9827,"BetMoney":"2"}],"PeriodNo":202612091082}`), &req)
	if err != nil {
		t.Fatalf("original H5 numeric PeriodNo payload rejected: %v", err)
	}
	if req.PeriodNo != "202612091082" {
		t.Fatalf("period=%q", req.PeriodNo)
	}
	if len(req.BetItems) != 1 || !req.BetItems[0].BetMoney.Equal(req.BetItems[0].BetMoney.Round(2)) {
		t.Fatalf("items=%+v", req.BetItems)
	}
}

func TestPlaceRequestAcceptsOriginalPCStringBetNo(t *testing.T) {
	var req PlaceRequest
	err := json.Unmarshal([]byte(`{"BetItems":[{"BetNo":"200201","Odds":"2.1982","BetMoney":2}],"PeriodNo":"20261214277"}`), &req)
	if err != nil {
		t.Fatalf("original PC string BetNo payload rejected: %v", err)
	}
	if len(req.BetItems) != 1 || req.BetItems[0].BetNo != 200201 {
		t.Fatalf("items=%+v", req.BetItems)
	}
}

func TestPlaceRequestRejectsNonIntegerBetNoString(t *testing.T) {
	var req PlaceRequest
	err := json.Unmarshal([]byte(`{"betItems":[{"betNo":"200201.5","odds":"2","betMoney":2}],"periodNo":"20261214277"}`), &req)
	if err == nil {
		t.Fatalf("fractional BetNo string accepted: %+v", req)
	}
}

func TestPlaceRequestAcceptsStringPeriodAndNumericMoney(t *testing.T) {
	var req PlaceRequest
	err := json.Unmarshal([]byte(`{"betItems":[{"betNo":100201,"odds":1.9827,"betMoney":2}],"periodNo":"202612091082"}`), &req)
	if err != nil {
		t.Fatalf("string PeriodNo payload rejected: %v", err)
	}
	if req.PeriodNo != "202612091082" || len(req.BetItems) != 1 {
		t.Fatalf("req=%+v", req)
	}
}

type bridgeIssuerRoutingStub struct {
	issuers []string
}

func (s *bridgeIssuerRoutingStub) ParseToken(token string) (int64, bool) { return 0, false }

func (s *bridgeIssuerRoutingStub) ParseBridgeFor(value, secret string, issuers ...string) (int64, string, bool) {
	s.issuers = append([]string(nil), issuers...)
	allowsMember := false
	for _, issuer := range issuers {
		if issuer == "member" {
			allowsMember = true
		}
	}
	if value == "member-cookie" && allowsMember {
		return 123, "member", true
	}
	if value == "agent-cookie" {
		for _, issuer := range issuers {
			if issuer == "agent" {
				return 456, "agent", true
			}
		}
	}
	if value == "admin-cookie" {
		for _, issuer := range issuers {
			if issuer == "admin" {
				return 0, "", true
			}
		}
	}
	return 0, "", false
}

func TestBetBridgeRouteAcceptsOnlyMemberIssuer(t *testing.T) {
	gin.SetMode(gin.TestMode)
	parser := &bridgeIssuerRoutingStub{}
	handler := NewHandler(&Service{}, parser, "bridge-secret")
	for _, value := range []string{"admin-cookie", "agent-cookie"} {
		ctx, _ := gin.CreateTestContext(httptest.NewRecorder())
		req := httptest.NewRequest(http.MethodGet, "/api/bet/history", nil)
		req.AddCookie(&http.Cookie{Name: "daxin_go_session", Value: value})
		ctx.Request = req
		if _, ok := handler.memberID(ctx); ok {
			t.Fatalf("%s accepted by member bet route", value)
		}
	}
	if len(parser.issuers) != 1 || parser.issuers[0] != "member" {
		t.Fatalf("bet route requested wrong bridge issuers: %v", parser.issuers)
	}
}
