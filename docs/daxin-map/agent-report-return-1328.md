# 代理 PC 报表两级返回（RIZ-1328 / RIZ-1303）

测试员2在独立 group2 副本实际点击了 2001、2102、2202、2300：下钻
4/4，两级原生「返回」0/8。明细与会员日汇总的 `PathInfo.NodeList`
都只给不可点击的根；标题栏没有链接时，前端按既有逻辑回到 `#!report`。

## 已有真实 2001 样本

来源：`capture-evidence/line-report-lv1-20261210-204159/maps/`。
表中元组顺序为 `(NodeLevel, IsLink, ChildType)`；不包含账户或会话信息。

| 响应 | 节点顺序 | 现有前端点击最后一个链接的目标 |
|---|---|---|
| 代理汇总 `summary-1.json` | `(2,1,0) → (3,0,1)` | 根汇总 |
| 直属会员列表 `summary-2.json` | `(2,1,0) → (3,1,1)` | 代理汇总，`childtype=1` |
| 会员日汇总 `member-summary.json` | `(2,1,0) → (3,1,1) → (11,0,1)` | 代理汇总，`childtype=1` |
| 注单明细 `bet-detail.json` | `(2,1,0) → (3,1,2) → (11,1,6)` | 会员日汇总，`childtype=6` |

会员日汇总的最后一条**链接**指向代理汇总，不一定等于浏览器历史中紧邻的
直属会员列表（该列表请求是 `childtype=2`）。测试员2的 sim 合成路径没有
中间代理层，应保留该回归，但多层树另以实际节点对应的目标为准，不能用
`history.back()` 替代点击或要求返回的 hash 与历史字面完全一致。

## 验收

- 准备相同的多级代理树、会员、营业日期范围和单游戏注单。在明细点击
  「返回」，确认落在原会员的日汇总；再点「返回」，确认目标是响应指定的
  代理汇总。两次均核对目标节点、`childtype`、游戏和日期范围。
- 四族直属会员路径：`python3 tools/verify_agent_report_back_1328.py`。根汇总
  可以显式带当前一级代理的 `parentid`；以返回请求的节点和参数验收。
  两级夹具对照：`python3 tools/verify_agent_report_c2.py --game 2001 --back fixture`
  （游戏可替换为 `2102`、`2202`、`2300`）。仅证明前端消费两个注入的
  节点链，第二级只验请求指向上级代理，不证明原生层级数据正确。
- 多级 2001 路径：`unshare --net sh -c 'ip link set lo up && python3 tools/verify_agent_report_native_1336.py --acceptance'`。
  从隔离 sim 的现有代理树和注单生成返回节点；验证明细限在所选一天、
  返回后恢复原两天日期范围，不注入响应或使用浏览器历史返回。
- Go 使用私有 PostgreSQL 的 `TestAgentReportReturnPathIntegration` 验证
  非空日汇总和注单明细各自的末级可点击节点。它不是 Go 浏览器验收；
  共享 nginx 的代理 `/Report/*` 仍走 Go，直连隔离代理端仍走 sim。

## 混选报表的明细标签

`gameIds` 是上层报表的游戏范围；明细的正数 `gameId` 只从该范围内筛选一个游戏，
不会扩大范围。`gameId=0` 恢复上层报表范围，返回日汇总时仍保留原 `gameIds` 和日期。
用 `verify_agent_report_native_1336.py --acceptance --mixed-tabs` 在仅回环网络中验证
2001 和 2300 的「全部 → 2300 → 全部 → 两级返回」，同时核对接口和渲染的注单，
不注入响应。Go 的过滤单独用私有 PostgreSQL 的 `TestAgentReportDetailGameTabIntegration` 验证。
