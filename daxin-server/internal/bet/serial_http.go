package bet

import (
	"encoding/json"
	"net/http"
	"regexp"
	"strconv"

	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
)

func serialName(game, no int) string {
	if game != 2202 && game != 2203 {
		return ""
	}
	switch no {
	case 431000:
		return "任选二"
	case 432000:
		return "任选二连组"
	case 433000:
		return "任选三"
	case 434000:
		return "选三前组"
	case 435000:
		return "任选四"
	case 436000:
		return "任选五"
	}
	return ""
}

// The largest pool has 10 numbers and at most C(10,5) = 252 groups.
var serialGroup = regexp.MustCompile(`^(0?[1-9]|1[0-9]|20)(,(0?[1-9]|1[0-9]|20)){1,4}$`)

// Both lists and the popup require the same complete persisted snapshot.
// The pool is the union of recorded groups. Never expand a pool into missing bets.
func serialSnapshot(row Bet) (name, pool string, groups []string) {
	name = serialName(row.GameID, row.BetNo)
	if name == "" {
		return row.BetNoName, "", nil
	}
	if row.BetStatus != 1 || (row.SettleStatus != 0 && row.SettleStatus != 1) ||
		row.MarketTypeID != row.BetNo/100 || row.UnitCount < 1 || row.UnitCount > 252 ||
		!row.Odds.IsPositive() || !row.BetMoney.IsPositive() ||
		!row.TotalMoney.Equal(row.BetMoney.Mul(decimal.NewFromInt(int64(row.UnitCount)))) ||
		json.Unmarshal(row.CombinationItems, &groups) != nil || len(groups) != row.UnitCount {
		return name, "", nil
	}
	pick := combinationPick(row.MarketTypeID)
	seen := make(map[string]bool, len(groups))
	numbers := map[int]bool{}
	for _, group := range groups {
		if !serialGroup.MatchString(group) {
			return name, "", nil
		}
		nums, err := parseNumberList(json.RawMessage(group))
		if err != nil || len(nums) != pick || !validDistinctPool(nums) {
			return name, "", nil
		}
		key := canonicalCombo(nums)
		if seen[key] {
			return name, "", nil
		}
		seen[key] = true
		for _, n := range nums {
			numbers[n] = true
		}
	}
	if len(numbers) > 10 {
		return name, "", nil
	}
	count := 1
	for i := 1; i <= pick; i++ {
		count = count * (len(numbers) - i + 1) / i
	}
	if count != len(groups) {
		return name, "", nil
	}
	values := make([]int, 0, len(numbers))
	for n := range numbers {
		values = append(values, n)
	}
	return name, canonicalCombo(values), groups
}

func serialListFields(row Bet) (string, int) {
	name, _, groups := serialSnapshot(row)
	if len(groups) > 0 {
		return name, 1
	}
	return name, 0
}

var ticketNumber = regexp.MustCompile(`^[1-9][0-9]{0,31}$`)

func (h *Handler) BetChildList(c *gin.Context) {
	c.Header("Cache-Control", "private, no-store")
	member, signedName, ok := h.memberIdentity(c)
	if !ok || member <= 0 {
		c.JSON(http.StatusUnauthorized, gin.H{"Status": 0, "Data": "token 无效"})
		return
	}
	missing := func() { c.JSON(http.StatusOK, gin.H{"Status": 2, "Data": "未找到连码注单"}) }
	query := c.Request.URL.Query()
	for _, key := range []string{"betId", "gameId", "periodNo"} {
		if len(query[key]) != 1 || !ticketNumber.MatchString(query.Get(key)) {
			missing()
			return
		}
	}
	id, err := strconv.ParseInt(query.Get("betId"), 10, 64)
	game := query.Get("gameId")
	if err != nil || (game != "2202" && game != "2203") {
		missing()
		return
	}
	db := h.service.db.WithContext(c.Request.Context())
	// A sim numeric ID may coincide with a different Go account.
	if signedName != "" {
		db = db.Where("(a.account = ? OR a.custom_account = ?)", signedName, signedName)
	}
	var row Bet
	result := db.Model(&Bet{}).Select("bets.*").
		Joins("JOIN accounts a ON a.member_id = bets.member_id").
		Where("a.member_level = 11 AND NOT a.is_disabled AND NOT a.is_locked").
		Where("bets.member_id = ? AND bets.id = ? AND bets.game_id = ? AND bets.period_no = ?", member, id, game, query.Get("periodNo")).
		Limit(1).Find(&row)
	if result.Error != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"Status": 0, "Data": "账本查询错误"})
		return
	}
	name, pool, groups := serialSnapshot(row)
	if len(groups) == 0 {
		missing()
		return
	}
	children := make([]gin.H, len(groups))
	for i, group := range groups {
		children[i] = gin.H{"ChildItem": group, "BetNoName": name, "BetMoney": row.BetMoney, "Odds": row.Odds}
	}
	c.JSON(http.StatusOK, gin.H{"Status": 1, "Data": gin.H{
		"BetId": row.ID, "GameId": row.GameID, "PeriodNo": row.PeriodNo, "BetNo": row.BetNo,
		"BetNoName": name, "BetCount": len(groups), "ChildItem": pool, "TotalMoney": row.TotalMoney, "ChildDatas": children,
	}})
}
