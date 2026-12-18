package bet

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/shopspring/decimal"
)

func TestPlaceItemUnmarshalIgnoresIllegalHandicap(t *testing.T) {
	samples := []string{
		`{"BetNo":201201,"Odds":1.9227,"BetMoney":2,"HandicapId":2.5}`,
		`{"betNo":"201201","odds":"1.9227","betMoney":"2","HandicapId":"abc"}`,
		`{"BetNo":201201,"Odds":1.9827,"BetMoney":2,"handicapId":{"bad":true}}`,
	}
	for _, raw := range samples {
		var item PlaceItem
		if err := json.Unmarshal([]byte(raw), &item); err != nil {
			t.Fatalf("illegal handicap must not reject the item: %s err=%v", raw, err)
		}
		if item.BetNo != 201201 || item.BetMoney.Cmp(decimal.NewFromInt(2)) != 0 {
			t.Fatalf("item=%+v raw=%s", item, raw)
		}
		if item.HandicapID != 0 {
			t.Fatalf("request handicap leaked into the item: %+v", item)
		}
	}
	for _, raw := range []string{
		`{"BetNo":"abc","Odds":1,"BetMoney":2,"HandicapId":1}`,
		`{"BetNo":2.5,"Odds":1,"BetMoney":2}`,
		`{"BetNo":201201,"Odds":1,"BetMoney":"abc","HandicapId":2.5}`,
	} {
		var item PlaceItem
		if err := json.Unmarshal([]byte(raw), &item); err == nil {
			t.Fatalf("other fields must stay strict: %s", raw)
		}
	}
	var request PlaceRequest
	err := json.Unmarshal([]byte(`{"GameId":2002,"PeriodNo":"20260105001","BetItems":[{"BetNo":"abc","Odds":1,"BetMoney":2,"HandicapId":2.5}]}`), &request)
	if err == nil || !strings.Contains(err.Error(), "betNo") {
		t.Fatalf("place request still accepted a bad betNo: %v", err)
	}
}
