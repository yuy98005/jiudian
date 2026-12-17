package monitor

import (
	"encoding/json"
	"reflect"
	"strconv"
	"strings"
	"testing"

	"github.com/shopspring/decimal"
)

var realBetRowKeys = []string{
	"BetId", "BetMoney", "BetNoFullName", "BetTime", "GameId", "GameName",
	"HoldMoney", "Odds", "OddsExtension", "Proxies", "ReturnWaterRate",
}

var detailOnlyKeys = []string{
	"MemberAccount", "HandicapName", "BetStatus", "SellStatus",
	"PeriodNo", "ResultStatus", "SettleStatus",
}

func TestRealBetListRowSchema(t *testing.T) {
	row := sampleDetailRow(nil)
	if row.OddsExtension != nil {
		t.Fatal("ordinary OddsExtension must stay nil")
	}
	raw := mustObject(t, mustJSON(t, row.RealBetRow))
	assertExactKeys(t, raw, realBetRowKeys)
	assertJSONInt(t, raw["GameId"])
	assertJSONInt(t, raw["BetId"])
	assertJSONInt(t, raw["BetMoney"])
	assertJSONInt(t, raw["HoldMoney"])
	assertJSONFloat(t, raw["Odds"])
	assertJSONFloat(t, raw["ReturnWaterRate"])
	if string(raw["OddsExtension"]) != "null" {
		t.Fatalf("OddsExtension = %s, want null", raw["OddsExtension"])
	}
	if string(raw["BetTime"]) != `"2026-12-17 23:54:33"` {
		t.Fatalf("BetTime = %s", raw["BetTime"])
	}
	assertSampleProxies(t, raw["Proxies"])

	projected := (&ListData{BetList: []BetRow{row}}).Real()
	again := mustObject(t, mustJSON(t, projected.BetList[0]))
	assertExactKeys(t, again, realBetRowKeys)

	detail := mustObject(t, mustJSON(t, row))
	for _, key := range realBetRowKeys {
		if _, ok := detail[key]; !ok {
			t.Fatalf("detail missing %s", key)
		}
	}
	for _, key := range detailOnlyKeys {
		if _, ok := detail[key]; !ok {
			t.Fatalf("detail missing %s", key)
		}
	}
	if string(detail["MemberAccount"]) != `"M1"` || string(detail["HandicapName"]) != `"A盘"` {
		t.Fatalf("detail identity = %s %s", detail["MemberAccount"], detail["HandicapName"])
	}
}

func TestRealBetProxyLadderKeepsEmptyLevels(t *testing.T) {
	proxies := buildRealProxies(4, "M1", []proxyShare{
		{Level: 6, MemberID: 66, Account: "A6", HoldRate: decimal.RequireFromString("12.5")},
		{Level: 5, MemberID: 0, Account: "company-virtual", HoldRate: decimal.NewFromInt(3)},
		{Level: 4, MemberID: 44, Account: "A4", HoldRate: decimal.NewFromInt(9)},
		{Level: 2, MemberID: 22, Account: "A2", HoldRate: decimal.NewFromInt(20)},
	})
	wantLevels := []int{11, 10, 9, 8, 7, 6, 5}
	if len(proxies) != len(wantLevels) {
		t.Fatalf("len = %d, want %d", len(proxies), len(wantLevels))
	}
	for i, level := range wantLevels {
		if proxies[i].Level != level {
			t.Fatalf("index %d level %d, want %d", i, proxies[i].Level, level)
		}
	}
	if proxies[0].Account != "M1" || !decimal.Decimal(proxies[0].HoldRate).IsZero() {
		t.Fatalf("member proxy = %+v", proxies[0])
	}
	if proxies[3].Account != "" || !decimal.Decimal(proxies[3].HoldRate).IsZero() {
		t.Fatalf("empty level 8 = %+v", proxies[3])
	}
	if proxies[5].Account != "A6" || !decimal.Decimal(proxies[5].HoldRate).Equal(decimal.RequireFromString("12.5")) {
		t.Fatalf("level 6 = %+v", proxies[5])
	}
	if proxies[6].Account != "" || !decimal.Decimal(proxies[6].HoldRate).Equal(decimal.NewFromInt(3)) {
		t.Fatalf("virtual level 5 = %+v", proxies[6])
	}
	body := mustJSON(t, proxies[5])
	raw := mustObject(t, body)
	assertExactKeys(t, raw, []string{"Account", "HoldRate", "Level"})
	assertJSONInt(t, raw["Level"])
	assertJSONFloat(t, raw["HoldRate"])
	assertJSONInt(t, mustObject(t, mustJSON(t, proxies[6]))["HoldRate"])
}

func TestRealBetProxyLevelsFollowViewer(t *testing.T) {
	if !reflect.DeepEqual(realBetProxyLevels(2), []int{11, 10, 9, 8, 7, 6, 5, 4, 3}) {
		t.Fatalf("level 2 = %v", realBetProxyLevels(2))
	}
	if !reflect.DeepEqual(realBetProxyLevels(10), []int{11}) {
		t.Fatalf("level 10 = %v", realBetProxyLevels(10))
	}
	if !reflect.DeepEqual(realBetProxyLevels(0), []int{11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1}) {
		t.Fatalf("level 0 = %v", realBetProxyLevels(0))
	}
	if len(realBetProxyLevels(11)) != 0 {
		t.Fatalf("member viewer = %v", realBetProxyLevels(11))
	}
}

func TestOddsExtensionStructRemainsUnsetForOrdinaryBets(t *testing.T) {
	ordinary := sampleDetailRow(nil)
	if string(mustObject(t, mustJSON(t, ordinary.RealBetRow))["OddsExtension"]) != "null" {
		t.Fatal("ordinary bet invented an extension")
	}
	// 三连/骰宝扩展口径未取证。这里只确认字段仍能输出数组，数值不是样本。
	extension := []Num{num(decimal.NewFromInt(1))}
	kept := sampleDetailRow(&extension)
	if string(mustObject(t, mustJSON(t, kept.RealBetRow))["OddsExtension"]) != "[1]" {
		t.Fatalf("extension capability = %s", mustObject(t, mustJSON(t, kept.RealBetRow))["OddsExtension"])
	}
}

func sampleDetailRow(extension *[]Num) BetRow {
	return assembleDetailRow(2, realBetInput{
		GameID:          2003,
		GameName:        "英国飞艇",
		BetID:           9101409,
		BetNoFullName:   "冠亚和 大",
		BetTime:         "2026-12-17 23:54:33",
		BetMoney:        decimal.NewFromInt(2),
		Odds:            decimal.RequireFromString("2.1982"),
		OddsExtension:   extension,
		ReturnWaterRate: decimal.RequireFromString("0.865"),
		HoldMoney:       decimal.NewFromInt(1),
		MemberAccount:   "M1",
		HandicapName:    "A盘",
		BetStatus:       1,
		PeriodNo:        "20261217287",
		ResultStatus:    "",
		SettleStatus:    0,
	})
}

func assertSampleProxies(t *testing.T, raw json.RawMessage) {
	t.Helper()
	var proxies []map[string]json.RawMessage
	if err := json.Unmarshal(raw, &proxies); err != nil {
		t.Fatal(err)
	}
	wantLevels := []int{11, 10, 9, 8, 7, 6, 5, 4, 3}
	if len(proxies) != len(wantLevels) {
		t.Fatalf("Proxies len = %d", len(proxies))
	}
	for i, level := range wantLevels {
		item := proxies[i]
		assertExactKeys(t, item, []string{"Account", "HoldRate", "Level"})
		assertJSONInt(t, item["Level"])
		assertJSONInt(t, item["HoldRate"])
		if string(item["Level"]) != strconv.Itoa(level) {
			t.Fatalf("level = %s, want %d", item["Level"], level)
		}
		if string(item["HoldRate"]) != "0" {
			t.Fatalf("hold = %s", item["HoldRate"])
		}
		wantAccount := `""`
		if level == 11 {
			wantAccount = `"M1"`
		}
		if string(item["Account"]) != wantAccount {
			t.Fatalf("level %d account = %s", level, item["Account"])
		}
	}
}

func mustJSON(t *testing.T, value any) []byte {
	t.Helper()
	body, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	return body
}

func mustObject(t *testing.T, body []byte) map[string]json.RawMessage {
	t.Helper()
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(body, &raw); err != nil {
		t.Fatal(err)
	}
	return raw
}

func assertExactKeys(t *testing.T, raw map[string]json.RawMessage, want []string) {
	t.Helper()
	if len(raw) != len(want) {
		t.Fatalf("keys=%v want=%v", keysOf(raw), want)
	}
	for _, key := range want {
		if _, ok := raw[key]; !ok {
			t.Fatalf("missing %s in %v", key, keysOf(raw))
		}
	}
}

func assertJSONInt(t *testing.T, raw json.RawMessage) {
	t.Helper()
	if _, err := strconv.Atoi(string(raw)); err != nil {
		t.Fatalf("want integer number, got %s", raw)
	}
}

func assertJSONFloat(t *testing.T, raw json.RawMessage) {
	t.Helper()
	text := string(raw)
	if !strings.Contains(text, ".") {
		t.Fatalf("want float number, got %s", text)
	}
	if _, err := strconv.ParseFloat(text, 64); err != nil {
		t.Fatalf("want float number, got %s", text)
	}
}

func keysOf(raw map[string]json.RawMessage) []string {
	out := make([]string, 0, len(raw))
	for key := range raw {
		out = append(out, key)
	}
	return out
}
