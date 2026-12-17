# RIZ-1409 滚单排除已结注单

归属：Go `GET /Monitor/GetRealBetList`。处理函数 `RealBetList` 走 `writeBetList(..., detail=false)`，查询是 `monitor.Service.List`。`shared/sim.py` 的 `api_monitor_real_bet_list` 仍固定返回空 `BetList`，这次没有改它。审计写的是 Go 查询。

基线：`origin/integration-work` = `822d5efaebe82885036bd48bd22000eab1f4711a`。分支 `local/backend/RIZ-1409/exclude-settled-from-real-bet-list`。产品提交 `e98f15802c4255eb2d026a6899a8eb0a8b515ef3`，父提交就是这个基线。没有 push，没有合并，没有开 PR，没有部署，没有重启共享服务，没有改 nginx，没有访问真实站，没有写 Linear，没有改 `/opt/workspaces/other-project`。

## 用了哪一列

注单表已有列，没有新字段，没有改表。

| 列 | 现有含义 | 滚单用法 |
|---|---|---|
| `bets.settle_status` | `0004_bets.sql`：0 未结算，1 已结算，2 注销退款。`settlement.go` 在开奖结果写入注单时把该列设为 1，同时写 `result_status` 和 `settle_time` | `= 0` 才留下 |
| `bets.bet_status` | 1 为有效注。会员未结仓把 `bet_status <> 1` 当作失败/撤销 | `= 1` 才留下 |

这就是 `OpenBets` 已经在用的条件：`settle_status = 0 AND bet_status = 1`。只加在滚单上。`GetBetList` 明细仍走原来的 `List`，已结行还在，响应里的 `SettleStatus` 也不动。

`RealBetRow` 的 11 个键没有加减。已结行是从查询结果里拿掉，不是从响应里删键。

## 为什么这样对得上

已结就是 `settle_status` 离开 0。已开奖落到这张注单上的记录，也是结算把 `settle_status` 写成 1。注单表没有单独的已开奖列。`draws.status`（0 未开，1 已开）在期号表上，`OpenBets` 不读它。开奖结果还没写进注单时，该行仍是 `settle_status = 0`，按未结留在滚单里。这和「同日未结行还在」一致。没有为了消隐去连 `draws`。

空列表外层没有改代码：仍然是 HTTP 200、`Status` 1、`Data.BetList` 为 `[]`、`Condition.RecordCount` 0、`PageCount` 1、`PageSize` 30。新测试用只有已结行的期号钉住了代理和管理令牌两条。

## 测试

修复前只跑新测试，预期失败：

```text
DAXIN_RUN_DB_TESTS=1 /usr/local/go/bin/go test ./internal/monitor/ -count=1 -run TestGetRealBetListExcludesSettledSameDay -v
```

`TestGetRealBetListExcludesSettledSameDay` 失败。当日游戏 2001 的滚单返回 9 个 id `[2485 2483 2482 2481 2480 2478 2477 2476 2475]`，其中含已结、注销、无效和另一期已结；期望只有 5 个未结有效 id `[2475 2480 2481 2482 2483]`。

修复后：

```text
cd daxin-server
set -a; source /opt/ops/secrets/daxin-go-runtime.env; set +a
DAXIN_RUN_DB_TESTS=1 /usr/local/go/bin/go test ./internal/monitor/ -count=1
```

`go test -json` 计数：通过 20，失败 0，跳过 0。包含 `TestGetRealBetListExcludesSettledSameDay`，以及原有的 `TestMonitorListIntegration`、`TestRealBetListRowSchema`、`TestOpenBetsViewerScopeIntegration`。子测试 `TestMonitorKenoDrawAndMissDataIntegration/2202` 和 `/2203` 各算 1。没有跑 `./internal/...` 全量，也没有跑 Python 回归。

新测试同时检查：当日已结、注销（`settle_status=2`）、无效（`bet_status=2`）不在滚单；同日未结有效注还在；游戏、期号、玩法 `betNo`、账号、注额 `total_money` 相等、查看者子树仍会排除不匹配的未结行；全条件命中时只剩那一笔未结。`GetBetList` 对只有已结行的期号仍返回 1 行且 `SettleStatus` 为 1。

## 没做的事

- 没有改 `shared/sim.py`。
- 没有改 `RealBetRow` 字段集合。
- 没有加表、没有加列、没有用 `draws.status` 把尚未结算的注单藏起来。
- 没有放宽子树、游戏、期号、玩法、账号、注额。
- 没有 push、合并、PR、部署、重启、nginx、真实站、Linear，也没有改主工作区。
