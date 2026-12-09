package bet

import (
	"encoding/json"
	"testing"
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
