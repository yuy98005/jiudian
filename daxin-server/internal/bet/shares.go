package bet

import (
	"errors"
	"fmt"

	"github.com/shopspring/decimal"
)

// 占成计算（settlement-spec 1.5，测试线实测验证）。
// 率值一律百分数：50 = 50%。

const (
	LevelTop        = 0  // 总控
	LevelCompany    = 1  // 公司
	LevelLv1        = 2  // 一级代理
	LevelMember     = 11 // 会员
	BalanceGroupAll = 1  // 彩种组（当前证据只有一组）
)

// ShareNode 链上一个节点的输入。chain[0]=会员，其后逐级向上，最后一个=一级代理。
type ShareNode struct {
	MemberID    int64
	Level       int             // 会员 11；代理 2-10
	LineTotal   decimal.Decimal // T_x：线总占成（代理；会员传 0）
	HoldOnChild decimal.Decimal // P：该节点在其下级线上、本游戏吃的上级占成
	WaterRate   decimal.Decimal // w：上级给该节点的线退水率；会员为实际退水
	Odds        decimal.Decimal // 该级与上级结算赔率（默认 = 成交赔率）
}

// ComputeShares 计算一注的各级实际占成。companyTotalHold = 公司总占成（默认 95）。
// 输出含总控(0)/公司(1)/代理(2-10)行；会员不是占成层。
// 恒等式：各级 hold_rate 之和 = 100；U_k = k 以上各级 h 之和（不含 k）。
func ComputeShares(chain []ShareNode, companyHoldLeft bool, companyTotalHold decimal.Decimal) ([]BetShare, error) {
	if len(chain) < 1 {
		return nil, errors.New("chain 不能为空")
	}
	if chain[0].Level != LevelMember {
		return nil, fmt.Errorf("chain[0] 必须是会员(level=11)，得到 %d", chain[0].Level)
	}
	if len(chain) > 1 && chain[len(chain)-1].Level != LevelLv1 {
		return nil, fmt.Errorf("链尾必须是一级代理(level=2)，得到 %d", chain[len(chain)-1].Level)
	}

	hundred := decimal.NewFromInt(100)
	// 退化情形：会员直属公司（无代理链）。公司吃公司总占成，总控吃剩余。
	if len(chain) == 1 {
		top := hundred.Sub(companyTotalHold)
		return []BetShare{
			{Level: LevelTop, MemberID: 0, HoldRate: top, UpperHoldSum: decimal.Zero, WaterRate: chain[0].WaterRate, Odds: chain[0].Odds},
			{Level: LevelCompany, MemberID: 0, HoldRate: companyTotalHold, UpperHoldSum: top, WaterRate: chain[0].WaterRate, Odds: chain[0].Odds},
		}, nil
	}
	// 自底向上：h_k = P(child)，剩余 r = T_k − P(child) − T_child 累计后按占余归分配
	holds := make(map[int]decimal.Decimal, len(chain)+1) // level -> h
	ids := make(map[int]int64, len(chain)+1)
	oddsByLevel := make(map[int]decimal.Decimal, len(chain)+1)
	waterByLevel := make(map[int]decimal.Decimal, len(chain)+1)
	leftoverTotal := decimal.Zero
	childT := decimal.Zero // 会员 T = 0
	for i := 1; i < len(chain); i++ {
		node := chain[i]
		holds[node.Level] = node.HoldOnChild
		ids[node.Level] = node.MemberID
		oddsByLevel[node.Level] = node.Odds
		waterByLevel[node.Level] = node.WaterRate
		r := node.LineTotal.Sub(node.HoldOnChild).Sub(childT)
		leftoverTotal = leftoverTotal.Add(r)
		childT = node.LineTotal
	}
	lv1 := chain[len(chain)-1]
	lv1Leftover := decimal.Zero
	companyLeftover := decimal.Zero
	if companyHoldLeft {
		companyLeftover = leftoverTotal
	} else {
		lv1Leftover = leftoverTotal
	}
	holds[LevelLv1] = holds[LevelLv1].Add(lv1Leftover)
	holds[LevelCompany] = companyTotalHold.Sub(lv1.LineTotal).Add(companyLeftover)
	holds[LevelTop] = hundred.Sub(companyTotalHold)
	ids[LevelCompany] = 0 // 公司/总控虚拟账户，报表按 level 聚合
	ids[LevelTop] = 0
	// 公司/总控赔率与退水沿用一级线（用户兼两角，内部拆分不影响总额）
	oddsByLevel[LevelCompany] = oddsByLevel[LevelLv1]
	oddsByLevel[LevelTop] = oddsByLevel[LevelLv1]
	waterByLevel[LevelCompany] = waterByLevel[LevelLv1]
	waterByLevel[LevelTop] = waterByLevel[LevelLv1]

	// U_k = k 以上各级 h 之和：从上往下累计
	levels := make([]int, 0, len(chain)+1)
	levels = append(levels, LevelTop, LevelCompany)
	for i := len(chain) - 1; i >= 1; i-- {
		levels = append(levels, chain[i].Level)
	}
	rows := make([]BetShare, 0, len(levels))
	upperSum := decimal.Zero
	for _, lv := range levels {
		rows = append(rows, BetShare{
			Level:        lv,
			MemberID:     ids[lv],
			HoldRate:     holds[lv],
			UpperHoldSum: upperSum,
			WaterRate:    waterByLevel[lv],
			Odds:         oddsByLevel[lv],
		})
		upperSum = upperSum.Add(holds[lv])
	}
	if !upperSum.Equal(hundred) {
		return nil, fmt.Errorf("各级占成合计 %s ≠ 100（线配置矛盾）", upperSum.String())
	}
	return rows, nil
}
