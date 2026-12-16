# RIZ-1492 跟投「彩种组」契约（按真实厂商资产取证）

范围：代理端 `#!followbet.list` / `#!followbet.add|edit` 与 `GET /FollowBet/GetFollowBetList`。
结论先行：**真实契约没有「按彩种组分别设跟投比例」**。真实页面是按彩种组**分列展示
「跟投对象」和「投注会员」的信用额度/现金余额**，比例与盈亏各只有一列；宾果彩组
是否出现由后端 `ENABLE_GAMES` 决定，当前真实站与本地九游戏都不含宾果彩，故两组列隐藏。
代理端模板已与真实厂商资产逐字节一致，本地不需要改产品，缺的是可复跑证据与契约文档。

## 一、证据（仓库内已脱敏归档，只读）

| 证据 | 路径 | SHA-256 |
|---|---|---|
| 真实厂商跟投列表模板 | `daxin-static/site/assets/c2.gs2566762andapple.com/Htmls/followbet/list.html` | `9c300d60ce4be00c4ca0fd835b943e272413057ebe1b8c50879c6d212aa708ce` |
| 真实厂商跟投新增/修改模板 | `daxin-static/site/assets/c2.gs2566762andapple.com/Htmls/followbet/add.html` | `bf296b41cfde01fb5c2ddff0ad8cc23d554555521700e78b049c16cf0f15e431` |
| 本地代理端列表模板 | `daxin-agent/webroot/Htmls/followbet/list.html` | `9c300d60ce4be00c4ca0fd835b943e272413057ebe1b8c50879c6d212aa708ce`（与真实**逐字节相同**） |
| 本地代理端新增模板 | `daxin-agent/webroot/Htmls/followbet/add.html` | 与真实模板仅差 UTF-8 BOM |
| 真实 zzk688 Global 快照 | `daxin-agent/capture/frame0-dom.html` | 九游戏 `IsTwMarkSix` 全 `false`，无宾果彩 GameId |
| 真实跟投列表响应（空） | `capture-evidence/agent-followbet-visual-20261209/api-FollowBet_GetFollowBetList.json` | `Details: []`，行形状只能取模板字段 |
| 真实跟投详情响应 | `capture-evidence/agent-followbet-visual-20261209/api-FollowBet_GetFollowBetDetail.json` | `Targets` 账号池结构 |
| 2026-12-16 真实逐页梳理 | `capture-evidence/real-site-survey-20261216/notes.md` §10 | 列名文本抓取（含隐藏单元格） |

## 二、真实契约

### 2.1 彩种组划分（唯一判据在模板里）

```js
var hasBingoGame = ENABLE_GAMES.some(function (g) {
  return [2402, 2007, 2008, 2106, 2107, 2108, 2109].indexOf(g.GameId) >= 0;
});
```

- **宾果彩组** = `GameId ∈ {2402, 2007, 2008, 2106, 2107, 2108, 2109}`（真实模板硬编码清单）。
- **高频彩组** = 其余已启用游戏（含本项目九游戏 2001/2002/2003/2102/2103/2202/2203/2300/2301）。
- 只有 `hasBingoGame` 为真时，宾果彩列可见、`跟投对象`/`投注会员` 表头 `colspan` 由 1 变 2；
  为假时宾果彩单元格仍渲染但 `display:none`（所以文本抓取会同时读到「高频彩」「宾果彩」）。

### 2.2 列表列与字段

| 列 | 真实字段 | 说明 |
|---|---|---|
| 序号 / 组名 | `FollowBetName` | 「组」= 一条跟投设置，不是彩种组 |
| 高频彩（跟投对象） | `TargetCredit` / `TargetBalance` | 信用(基本)额度 / 信用(现金)余额 |
| 宾果彩（跟投对象） | `TargetCreditMarkSixTw` / `TargetBalanceMarkSixTw` | 仅宾果彩启用时可见 |
| 跟投比例(%) | `FollowBetRate` | **单列**，一个跟投组一个比例 |
| 高频彩（投注会员） | `MemberCredit` / `MemberBalance` | |
| 宾果彩（投注会员） | `MemberCreditMarkSixTw` / `MemberBalanceMarkSixTw` | |
| 盈亏 | `MemberProfit` | **单列**，不分彩种组 |
| 状态 | `FollowBetStatus` | 1=跟投中，2/3=作业中，其余=未启动 |
| 操作 | `FollowBetSettingId` / `SwitchingTime` | 启停、修改、删除、日志 |

`add.html` 印证：跟投对象设置只有一处 `FollowBetRate`（`range="1,999999"`）、一处
`FollowBetOrientation`（正跟/反跟）、游戏复选来自 `ENABLE_GAMES` 中 `IsEnableFollowBet` 为真的项，
默认全选。**不存在按彩种组分别设比例的表单**。

## 三、本地实现现状

| 项 | 状态 | 依据 |
|---|---|---|
| 列表模板与真实逐字节一致 | 已实现 | `diff` 为空 |
| 宾果彩列按 `ENABLE_GAMES` 门控（隐藏/可见、`colspan`） | 已实现并本轮实测 | 驱动 A2/A3/C1 |
| 单比例、单盈亏列 | 已实现并本轮实测 | 驱动 A4 |
| 列表接口返回四个 `MarkSixTw` 字段 | 已落字段（恒 0） | `shared/sim.py` `_followbet_list_row` |
| 组间隔离（停一个组不影响另一个） | 已实现并本轮实测 | 驱动 B7/B8 |
| 游戏范围隔离（范围外的组不跟投） | 已实现并本轮实测 | 驱动 B5 |
| 各组比例独立生效 | 已实现并本轮实测 | 驱动 B6（20% / 10%） |
| 彩种组**钱包**（宾果彩独立额度/余额） | **未实现**，仅落字段 | 无账号级分组钱包证据 |
| 宾果彩游戏本身 | 本地不启用 | 真实站同样未启用 |

## 四、与 Linear 验收原文的差异（需牵头裁定，未改 Linear）

原文「跟投比例与盈亏都是按彩种组分别两列」与真实厂商资产矛盾：

1. `FollowBetRate`、`MemberProfit` 在模板与表单里都只有一列；
2. 真正成对的是「跟投对象」「投注会员」的额度/余额四组字段（`…MarkSixTw` 后缀）；
3. 原文列名清单与 2026-12-16 表头文本抓取一致，而宾果彩单元格在未启用时是
   `display:none` 仍参与 `textContent`，文本抓取会误读成「两组比例/盈亏」。

另：梳理笔记写「快乐彩属宾果彩」，与模板硬编码清单冲突（2202/2203 不在宾果彩清单内）。
本单**不据此改代码**，按「证据不足只落字段、不接业务」处理；若业务确有此划分，需另出证据。

## 五、复跑

```bash
cd .devin/worktrees/frontend-2/RIZ-1492/implement-followbet-game-grouping-per-real-contract
python3 tools/verify_agent_followbet_game_grouping_1492.py
# 结果：capture-evidence/local-verification/frontend-2/RIZ-1492/implement-followbet-game-grouping-per-real-contract/result.json
```

驱动用 `local_sim_harness` 私有 state/bets + 回环临时端口，代理端登录 zzk688888、会员端登录
huiyuan111（本地短密码，仅直连隔离端口有效）。场景：A 无宾果彩结构、B 三组隔离与比例、
C 宾果彩合成夹具（注入 `GameId=2007`，零业务写）、D 写边界与既有注单不变。

## 六、未验 / 边界

- 真实站宾果彩**开启态**未观测（真实 Global 九游戏均无宾果彩 GameId）。
- 真实站非空跟投列表未观测（2026-12-09 抓取为空），行形状取自真实模板字段。
- 宾果彩钱包口径无证据：本地四个 `MarkSixTw` 字段恒 0，未接业务计算。
- 管理端（公司视角）同页为全栈1 范围，本单只验代理端；管理端模板同样已含该门控。
- 隔离端 server.py 硬编码从主仓 `shared/` 导入 `sim.py`；本轮 followbet 相关函数与冻结树
  逐字节相同（diff 无 followbet 变更），结果按此记录。
