# RIZ-1367 · 会员 PC 读源复核

基线：`dc5905294c6744dc00b2ce0da75161d70469311a`。本轮验证 PC 对 Go 账本/策略的消费契约，不代表整单通过；H5 两套布局另验。

同一合成会员、2001 彩种：sim 信用/余额为 41/29，注单为一笔 7 元未结包注。用临时回环 Go HTTP 桩改变策略和账本响应，sim 注单保持不变。Chromium 从同一入口进入，切换场景时刷新并重新打开个人资讯、周历史。历史明细由浏览器同源 GET 验接口，不计作下钻实点。

| PC 页面 / GET | 字段 | 来源 |
| --- | --- | --- |
| 首页 `/Member/MemberInfo` | `Credit`、`Balance` | Go `/ledger`；策略未命中或非严格失败则读 sim 钱包。接口与 DOM 已验。 |
| 首页 `/Member/MemberInfo` | 未结 `BetMoney`、最近 `BetData`（玩法、赔率、注额、时间） | sim 同户同彩种注单，Go 钱包为零时仍返回本地注单。接口与 DOM 已验。 |
| 个人资讯 `/App/GetPersonalInfo` | `Account`、`Credit`、`Balance` | 账号仍取 sim；钱包与首页同一读源决策。DOM 核对账号和信用；余额只验响应。 |
| 周历史 `/App/GetHistory?gameid=2001` | `BetHistory`：笔数、金额、退水、盈亏 | Go `Days` 或 sim 日汇总；Go 返回 `Days=[]` 时日行和周合计归零。接口核对四项汇总，DOM 核对本周笔数。 |
| 日/期/明细 `/Member/GetBetDateSummary`、`/Member/GetBetPeriodSummary`、`/Member/GetBetDateDetail` | 日/彩种、期号汇总、`DataList` | 对应 Go `/ledger/date`、`/ledger/period`、`/ledger/detail`，未接管时读 sim。日/期是静态核对；明细实测日期、彩种、未结状态和期号过滤参数及返回注单 ID。 |
| 下注状况 `/App/GetBetDetails?fail=0&gameid=2001`；包注 `/App/GetPackageBets` | `BetDetails`、`Bets` | 仍读 sim，Go 空态下两处均有本地哨兵，均未请求 Go。下注状况另核对 DOM；包注只验响应。 |

| 场景 | 信用/余额（首页与个人资讯） | 本周笔数/金额/退水/盈亏 | 历史明细注单 ID |
| --- | --- | --- | --- |
| Go 命中，显式零值及 `Days=[]` | 0/0 | 0/0/0/0 | 空 |
| Go 命中，非空；刷新重开 | 23/17 | 2/19/1/3 | 91367002（Go） |
| 策略未命中（`Source=sim`）；刷新重开 | 41/29 | 1/7/0/0 | 91367001（sim） |
| 策略命中，账本及明细 HTTP 503，非严格；刷新重开 | 41/29 | 1/7/0/0 | 91367001（sim） |

**首处差异**：严格模式下 `/ledger` 返回 HTTP 503，sim 抛错，但 `daxin-member/server.py` 的 `mock_api` 捕获异常后转读静态 `GetHistory.json`，PC 请求实际得到 HTTP 200、`Status=1`，响应与静态 mock 全等；不是隔离 sim 哨兵回退，也不是对浏览器报错。另一个已观察到的契约差异：浏览器周历史选择 2001 后带 `gameid=2001`，sim 发给 Go 的快照请求仅带 `account` 和 `days=21`，但明细请求带 `game_id=2001`。因此不能将 Go 周历史结果解释为已验证按彩种过滤。

复跑（从本工作树执行，输出到私有目录）：

```sh
python3 tools/run_loopback.py python3 -B tools/verify_riz1367_pc_read_source.py --output /path/to/private/pc.json
```

首轮驱动退出码为 0；记录 `complete=true`、`deniedBrowserRequests=0`、`simBetsUnchanged=true`。未连接 Go 数据库，未验证真实策略表、其它彩种、历史下钻 DOM、严格失败 UI 或 H5。

## 返修：严格失败的 HTTP 响应

在 `b08bf42` 上先用新的严格断言确认 PC 原行为为 HTTP 200、`Status=1`，断言失败。修复后，会员 HTTP 入口只拦截严格账本专用异常，返回 HTTP 503、`Status=2` 和 `Cache-Control: no-store`，不读取静态 mock，也不泄露上游错误细节。

同一复跑命令在隔离环境验证 Chromium PC 与 WebKit 触控 H5 `Layout_1`、`Layout_2`：三个实际导航发出的 `/App/GetHistory` 请求均收到 HTTP 503、`Status=2`。PC 原有成功空账本、显式零值、非空、策略未命中与非严格回退断言仍通过；8 个账本单测通过。未验证错误提示文案的 DOM，也未改周历史彩种过滤或布局逻辑。

## 第二次返修：H5 报表不再把旧数据当成新筛选结果

在 `5e0951e` 上，先加载「全部彩种」的 sim 7 元记录，再令严格请求返回 503、切到「英国赛车」。HTTP 正确失败，但浏览器回归因未显示错误提示而失败。

四个 H5 游戏家族的 `WeekStat` 现于请求开始重置旧行，查询期间显示加载状态。失败显示「历史查询失败，请重试」而不显示报表行；只接受当前筛选请求的回调，防止较早响应覆盖当前状态。成功的空 Go 账本仍显示日行与零合计，不显示失败提示。

同一复跑命令在 2001 彩种的 WebKit 两套布局均验证：非空旧报表切筛选后收到 503、错误提示可见且旧行数为 0；失败首载同样提示；恢复 Go 空账本并刷新后本周有 8 行（7 日加合计），合计金额为 0，错误提示消失。Chromium PC 原有矩阵仍通过，合成注单文件未变。四个家族的 bundle 均通过 JavaScript 语法检查；其它家族未逐一做浏览器回归。未改接口、彩种读源规则或布局持久化。
