package bet

import "testing"

func TestEmbeddedOddsCatalogBaseline(t *testing.T) {
	catalog, err := LoadOddsCatalog()
	if err != nil {
		t.Fatal(err)
	}
	wantCounts := map[int]int{1: 171, 2: 92, 3: 320, 4: 52}
	for gameType, want := range wantCounts {
		if got := catalog.Count(gameType); got != want {
			t.Fatalf("type %d count=%d want %d", gameType, got, want)
		}
	}
	row, ok := catalog.Lookup(2001, 201101)
	if !ok {
		t.Fatal("missing racing odds row")
	}
	if row.Odds.String() != "9.9135" || row.MarketTypeID != 2011 {
		t.Fatalf("unexpected racing row: %+v", row)
	}
	if _, ok := catalog.Lookup(2300, 1300201); !ok {
		t.Fatal("missing k3 total row")
	}
}
