# 真实成功 Schema 证据缺口盘点

> 生成脚本：`tools/scan_schema_evidence_gaps.py`。只读取本地 `alignment-inventory.json` 与 `capture-evidence`，不登录真实站、不访问外网、不探测/重启本地服务。

## 口径说明

- API 匹配：去掉 query、ASP.NET cookieless session `/(S(...))` 与尾部 `/` 后按 path 精确匹配。
- 端别归因：会员只接受 `f` 系域名，代理只接受 `b` 系域名；有 `game_id` 的行还要求域名以该游戏 ID 开头，避免跨端/跨游戏污染。`hhg5589.net` 入口域端别 ambiguous，不用于业务 API 归因。
- `real_success` 只承认 `Status=1` 且 `Data` 为非空 dict/list 的响应；标量成功不能证明业务 schema。
- `Status=3`，或响应/Data 含“重新登录、信息过期、账号退出、账号锁定、IP 锁定”等文本，一律归为登录失效/锁定噪音，**不计为真实业务错误**。
- 重定向、无 body、空 body 不作为 schema 证据；404 只有状态/字节数符合 404/934 才进入 `real_http404_only`。
- 风险分是排序启发值，不是通过率：优先突出“本地 HTTP 200/JSON Status=1，但真实端只有错误、噪音、空成功、404 或无证据”的接口；真实业务错误/404 与本地错误/404 已同向时降权。

## 总数

| 指标 | 数量 |
|---|---:|
| inventory 页面行总数 | 549 |
| 有 API、纳入扫描的行 | 461 |
| 无 API、未纳入扫描的行 | 88 |
| 唯一接口组（端+游戏+API path） | 354 |
| 跨游戏唯一 API（端+API path） | 74 |
| capture-evidence 响应记录 | 11110 |
| 覆盖 capture 目录数 | 113 |
| 行级匹配到的响应记录（可重复） | 2630 |
| 行级匹配到的唯一响应记录 | 902 |
| 本地 `local_api.state=ok` 但无真实成功证据的行 | 226 |
| 本地 JSON `Status=1` 但无真实成功证据的行 | 109 |

## 按分类计数（行级）

| 分类 | 含义 | 行数 | 占比 |
|---|---|---:|---:|
| `real_success` | 真实成功证据 | 222 | 48.2% |
| `real_success_empty_only` | 仅空成功 | 0 | 0.0% |
| `real_business_error_only` | 仅真实业务错误 | 98 | 21.3% |
| `real_auth_noise_only` | 仅登录失效/锁定噪音 | 27 | 5.9% |
| `real_http404_only` | 仅真实 404/934 | 5 | 1.1% |
| `no_real_api_evidence` | 完全无真实响应体证据 | 107 | 23.2% |
| `mixed_evidence` | 混合/未归类证据 | 2 | 0.4% |

## 按会员/代理分组

| 端 | 行数 | 真实成功 | 仅空成功 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合 | 本地ok无成功证据 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| member | 170 | 114 | 0 | 50 | 6 | 0 | 0 | 0 | 56 |
| agent | 291 | 108 | 0 | 48 | 21 | 5 | 107 | 2 | 170 |

## 按游戏分组

| 端 | 游戏 | 行数 | 真实成功 | 仅空成功 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| agent | shell | 44 | 16 | 0 | 2 | 2 | 0 | 23 | 1 |
| agent | 2001 | 27 | 14 | 0 | 6 | 5 | 1 | 0 | 1 |
| agent | 2002 | 27 | 12 | 0 | 7 | 7 | 1 | 0 | 0 |
| agent | 2003 | 27 | 6 | 0 | 0 | 0 | 0 | 21 | 0 |
| agent | 2102 | 25 | 10 | 0 | 7 | 7 | 1 | 0 | 0 |
| agent | 2103 | 25 | 4 | 0 | 0 | 0 | 0 | 21 | 0 |
| agent | 2202 | 34 | 20 | 0 | 13 | 0 | 1 | 0 | 0 |
| agent | 2203 | 34 | 13 | 0 | 0 | 0 | 0 | 21 | 0 |
| agent | 2300 | 24 | 10 | 0 | 13 | 0 | 1 | 0 | 0 |
| agent | 2301 | 24 | 3 | 0 | 0 | 0 | 0 | 21 | 0 |
| member | 2001 | 18 | 11 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2002 | 18 | 11 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2003 | 18 | 11 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2102 | 22 | 16 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2103 | 22 | 16 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2202 | 23 | 17 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2203 | 23 | 17 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2300 | 13 | 8 | 0 | 5 | 0 | 0 | 0 | 0 |
| member | 2301 | 13 | 7 | 0 | 0 | 6 | 0 | 0 | 0 |

## Top 50 高风险接口

> 按“端 + API path”跨游戏去重，避免同一接口的 9 个游戏副本挤占榜单；游戏级明细见“按游戏分组”和 JSON `interface_groups`。排序先看单点最高风险，再看本地伪成功行数与覆盖行数。

| # | 风险 | 端 | API | 路由 | 覆盖 | 真实分类分布 | 本地Status=1缺口 | 证据类型 | 主要原因 |
|---:|---:|---|---|---|---|---|---:|---|---|
| 1 | 170 | agent | `/Member/GetMemberQuickLimitWater` | account.account_returnwater | 9行/9游戏 | 成功×1,业务错误×4,无证据×4 | 6 | business_error,success_schema | 仅真实业务错误, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 工单特别关注接口，…+3 |
| 2 | 165 | agent | `/Monitor/GetSellOddsAndWater` | monitor.companysellbet, monitor.sellbet | 18行/9游戏 | 业务错误×10,无证据×8 | 14 | business_error | 仅真实业务错误, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, dialog-only 路由，需真实上下文，…+2 |
| 3 | 160 | agent | `/App/GetPackageBets` | betpackagelist | 9行/9游戏 | 业务错误×5,无证据×4 | 7 | business_error | 仅真实业务错误, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 完全无真实响应体证据，…+1 |
| 4 | 160 | agent | `/SystemLog/GetNoticeLogs` | log.log | 1行/shell | 业务错误×1 | 1 | business_error | 仅真实业务错误, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 5 | 155 | agent | `/Member/GetMemberSetting` | account.account_basic | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 上下文路由，裸调错误不能当成功 schema |
| 6 | 150 | agent | `/SettingBetLimit/GetSetting` | setting.betlimit | 9行/9游戏 | 业务错误×2,登录噪音×3,无证据×4 | 5 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+2 |
| 7 | 150 | agent | `/SettingExtra/GetExtraSetting` | setting.other | 9行/9游戏 | 业务错误×2,登录噪音×3,无证据×4 | 5 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+3 |
| 8 | 150 | agent | `/SettingOddsReduce/GetSettingOddsAutoReduce` | setting.oddsdrop | 9行/9游戏 | 业务错误×2,登录噪音×3,无证据×4 | 5 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+2 |
| 9 | 150 | agent | `/SettingOddsReduce/GetSettingOddsReduce` | setting.oddsreduce | 9行/9游戏 | 业务错误×2,登录噪音×3,无证据×4 | 5 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+3 |
| 10 | 150 | agent | `/SettingOddsWater/GetSettingOdds` | setting.odds | 9行/9游戏 | 业务错误×2,登录噪音×3,无证据×4 | 5 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+2 |
| 11 | 150 | agent | `/Stat/GetBetData` | stat.stat | 9行/9游戏 | 成功×3,登录噪音×2,无证据×4 | 5 | auth_noise,success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功, 仅登录失效/锁定噪音，…+1 |
| 12 | 150 | agent | `/DrawResult/GetResultList` | result | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 13 | 150 | agent | `/Member/GetMemberList` | account.list | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 14 | 150 | agent | `/Member/GetMemberSecurityInfo` | securityInfo | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 15 | 150 | agent | `/Member/GetPersonalSettingInfo` | info | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 16 | 150 | agent | `/Monitor/GetRealBetList` | monitor.betlist | 9行/9游戏 | 成功×5,无证据×4 | 4 | success_schema | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 17 | 150 | agent | `/Report/GetLedgerSummary` | report.ledger, total_report.ledger | 2行/shell | 无证据×2 | 2 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 18 | 150 | agent | `/Report/GetReportBetDetail` | report.detail, total_report.detail | 2行/shell | 无证据×2 | 2 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 19 | 150 | agent | `/Report/GetReportMemberSummary` | report.member_summary, total_report.member_summary | 2行/shell | 无证据×2 | 2 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 20 | 150 | agent | `/FollowBet/GetFollowBetDetail` | followbet.edit | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 21 | 150 | agent | `/FollowBet/GetFollowBetLog` | followbet.log | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 22 | 150 | agent | `/ProfitReport/GetReportBetDetail` | profit_report.detail | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 23 | 150 | agent | `/ProfitReport/GetReportMemberSummary` | profit_report.member_summary | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 24 | 150 | agent | `/Report/GetReportDiscountBetDetail` | report.discount_detail | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 25 | 150 | agent | `/Report/GetReportDiscountMemberSummary` | report.discount_member_summary | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 26 | 150 | agent | `/Report/GetReportDiscountSummary` | report.discount | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 27 | 150 | agent | `/Report/GetSellLedgerSummary` | report_sell.ledger | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 28 | 150 | agent | `/Report/GetSellReportDetail` | report_sell.detail | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 29 | 150 | agent | `/Report/GetSellReportSummary` | report_sell.list | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 30 | 150 | agent | `/SubCompany/GetSubCompanyList` | subcompany.subcompany | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 31 | 150 | agent | `/TradingBackendReport/GetContributionSummery` | trading_backend_report.contribution | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 32 | 150 | agent | `/TradingBackendReport/GetInit` | trading_backend_report.trading_backend_report | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 33 | 150 | agent | `/TradingBackendReport/GetLedgerReport` | trading_backend_report.ledger | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 34 | 150 | agent | `/TradingBackendReport/GetReportBetDetail` | trading_backend_report.detail | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 35 | 150 | agent | `/TradingBackendReport/GetReportMemberSummary` | trading_backend_report.member_summary | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 36 | 150 | agent | `/TradingBackendReport/GetReportSummary` | trading_backend_report.list | 1行/shell | 无证据×1 | 1 | - | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 37 | 140 | member | `/App/GetPackageBets` | betpackagelist | 9行/9游戏 | 成功×8,登录噪音×1 | 1 | auth_noise,success_schema | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 38 | 140 | agent | `/ProfitReport/GetLedgerSummary` | profit_report.ledger | 1行/shell | 登录噪音×1 | 1 | auth_noise | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 39 | 140 | agent | `/Report/GetContributionSummery` | profit_report.contribution | 1行/shell | 登录噪音×1 | 1 | auth_noise | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 40 | 110 | agent | `/ProfitReport/GetReportSummary` | profit_report.list | 1行/shell | 混合×1 | 1 | auth_noise,business_error | 混合/未归类证据, 本地 HTTP 200, 本地 JSON Status=1，可能冒充真实成功 |
| 41 | 110 | agent | `/Monitor/GetBetList` | monitor.detail | 9行/9游戏 | 业务错误×5,无证据×4 | 0 | business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=2, 工单特别关注接口，…+2 |
| 42 | 100 | agent | `/Monitor/GetQuickOdds` | monitor.tiaopei | 9行/9游戏 | 业务错误×5,无证据×4 | 0 | business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=2, 仅真实业务错误 |
| 43 | 100 | agent | `/SettingBasic/GetBasicSetting` | setting.basic | 9行/9游戏 | 业务错误×5,无证据×4 | 0 | business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=2, 仅真实业务错误 |
| 44 | 100 | agent | `/Stat/SellDetailInitial` | stat.detail | 9行/9游戏 | 业务错误×2,登录噪音×2,无证据×4,混合×1 | 0 | auth_noise,business_error | 完全无真实响应体证据, 本地 HTTP 200, 本地 JSON Status=2, 仅登录失效/锁定噪音，…+3 |
| 45 | 95 | member | `/Member/GetBetDateSummary` | history.date | 9行/9游戏 | 业务错误×8,登录噪音×1 | 0 | auth_noise,business_error | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=2, 上下文路由，裸调错误不能当成功 schema，…+1 |
| 46 | 95 | member | `/Member/GetBetPeriodSummary` | history.period | 9行/9游戏 | 业务错误×8,登录噪音×1 | 0 | auth_noise,business_error | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=2, 上下文路由，裸调错误不能当成功 schema，…+1 |
| 47 | 90 | agent | `/SystemLog/GetOddsChangeMarquee` | oddslog.dialog_oddslog | 9行/9游戏 | 404×5,无证据×4 | 0 | http404 | 完全无真实响应体证据, 本地接口状态=http_404, 仅真实 404/934 |
| 48 | 90 | member | `/WayBet/GetDoubleDetail` | waybet.double | 9行/9游戏 | 业务错误×8,登录噪音×1 | 0 | auth_noise,business_error | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=2, 仅真实业务错误 |
| 49 | 90 | member | `/WayBet/GetDragonDetail` | waybet.dragon | 9行/9游戏 | 业务错误×8,登录噪音×1 | 0 | auth_noise,business_error | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=2, 仅真实业务错误 |
| 50 | 90 | member | `/WayBet/GetPositionDetail` | waybet.position | 9行/9游戏 | 业务错误×8,登录噪音×1 | 0 | auth_noise,business_error | 仅登录失效/锁定噪音, 本地 HTTP 200, 本地 JSON Status=2, 仅真实业务错误 |

## 特别单列：重点接口

### `/Member/GetMemberQuickLimitWater`

| 行 ID | 游戏 | 本地 state/Status | 真实分类 | 命中/可读 | 错误/噪音摘要 |
|---|---|---|---|---|---|
| `agent-2001-account.account_returnwater` | 2001 | ok/1 | 真实成功证据 | 5/5 | 参数错误(GMDACL1) |
| `agent-2002-account.account_returnwater` | 2002 | ok/1 | 仅真实业务错误 | 1/1 | 参数错误(GMDACL1) |
| `agent-2003-account.account_returnwater` | 2003 | ok/1 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2102-account.account_returnwater` | 2102 | ok/1 | 仅真实业务错误 | 1/1 | 参数错误(GMDACL1) |
| `agent-2103-account.account_returnwater` | 2103 | ok/1 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2202-account.account_returnwater` | 2202 | ok/1 | 仅真实业务错误 | 1/1 | 参数错误(GMDACL1) |
| `agent-2203-account.account_returnwater` | 2203 | ok/1 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2300-account.account_returnwater` | 2300 | ok/2 | 仅真实业务错误 | 2/2 | 参数错误(GMDACL1) |
| `agent-2301-account.account_returnwater` | 2301 | ok/2 | 完全无真实响应体证据 | 0/0 | - |

### `/Monitor/GetBetList`

| 行 ID | 游戏 | 本地 state/Status | 真实分类 | 命中/可读 | 错误/噪音摘要 |
|---|---|---|---|---|---|
| `agent-2001-monitor.detail` | 2001 | ok/2 | 仅真实业务错误 | 2/2 | 参数错误bl1 |
| `agent-2002-monitor.detail` | 2002 | ok/2 | 仅真实业务错误 | 1/1 | 参数错误bl1 |
| `agent-2003-monitor.detail` | 2003 | ok/2 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2102-monitor.detail` | 2102 | ok/2 | 仅真实业务错误 | 1/1 | 参数错误bl1 |
| `agent-2103-monitor.detail` | 2103 | ok/2 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2202-monitor.detail` | 2202 | ok/2 | 仅真实业务错误 | 1/1 | 参数错误bl1 |
| `agent-2203-monitor.detail` | 2203 | ok/2 | 完全无真实响应体证据 | 0/0 | - |
| `agent-2300-monitor.detail` | 2300 | ok/2 | 仅真实业务错误 | 1/1 | 参数错误bl1 |
| `agent-2301-monitor.detail` | 2301 | ok/2 | 完全无真实响应体证据 | 0/0 | - |

## 特别单列：context_required / dialog_only 路由

| 端 | 路由 | 类型 | 行数 | 接口 | 分类计数 | 本地ok无真实成功 |
|---|---|---|---:|---|---|---:|
| agent | `account.account_basic` | context_required | 9 | `/Member/GetMemberSetting` | no_real_api_evidence:4,real_success:5 | 4 |
| agent | `account.account_returnwater` | context_required | 9 | `/Member/GetMemberQuickLimitWater` | no_real_api_evidence:4,real_business_error_only:4,real_success:1 | 8 |
| agent | `monitor.companysellbet` | dialog_only | 9 | `/Monitor/GetSellOddsAndWater` | no_real_api_evidence:4,real_business_error_only:5 | 9 |
| agent | `monitor.detail` | dialog_only | 9 | `/Monitor/GetBetList` | no_real_api_evidence:4,real_business_error_only:5 | 9 |
| agent | `monitor.sellbet` | dialog_only | 9 | `/Monitor/GetSellOddsAndWater` | no_real_api_evidence:4,real_business_error_only:5 | 9 |
| member | `history.date` | context_required | 9 | `/Member/GetBetDateSummary` | real_auth_noise_only:1,real_business_error_only:8 | 9 |
| member | `history.detail` | context_required | 9 | `/Member/GetBetDateDetail` | real_success:9 | 0 |
| member | `history.period` | context_required | 9 | `/Member/GetBetPeriodSummary` | real_auth_noise_only:1,real_business_error_only:8 | 9 |

<details><summary>展开全部 context/dialog 行级明细（72 行）</summary>

| 行 ID | 路由 | 接口 | 分类 | 本地 state/Status | 证据类型 | 风险 |
|---|---|---|---|---|---|---|
| `agent-2001-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 真实成功证据 | ok/1 | success_schema | 0 |
| `agent-2001-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 真实成功证据 | ok/1 | business_error,success_schema | 0 |
| `agent-2002-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 真实成功证据 | ok/1 | success_schema | 0 |
| `agent-2002-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2003-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2003-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2102-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 真实成功证据 | ok/1 | success_schema | 0 |
| `agent-2102-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2103-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2103-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2202-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 真实成功证据 | ok/1 | success_schema | 0 |
| `agent-2202-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2203-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2203-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2300-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 真实成功证据 | ok/1 | success_schema | 0 |
| `agent-2300-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2301-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2301-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `member-2001-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2001-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2001-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2002-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2002-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2002-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2003-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2003-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2003-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2102-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2102-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2102-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2103-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2103-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2103-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2202-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2202-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2202-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2203-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2203-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2203-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2300-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2300-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | success_schema | 0 |
| `member-2300-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2301-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 95 |
| `member-2301-history.detail` | `history.detail` | `/Member/GetBetDateDetail` | 真实成功证据 | ok/1 | auth_noise,success_schema | 0 |
| `member-2301-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 95 |
| `agent-2001-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2001-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2001-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2002-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2002-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2002-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2003-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2003-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2003-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2102-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2102-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2102-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2103-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2103-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2103-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2202-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2202-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2202-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2203-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2203-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2203-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2300-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `agent-2300-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2300-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `agent-2301-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/2 | - | 105 |
| `agent-2301-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2301-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/2 | - | 105 |

</details>

## 特别单列：本地 `local_api.state=ok` 但无真实成功证据

共 **226** 行；其中本地 JSON `Status=1` 的有 **109** 行。先按端/游戏汇总，完整行级明细在折叠区内。

| 端 | 游戏 | 行数 | 本地Status=1 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合/其他 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| agent | 2001 | 12 | 8 | 6 | 5 | 0 | 0 | 1 |
| agent | 2002 | 14 | 10 | 7 | 7 | 0 | 0 | 0 |
| agent | 2003 | 20 | 16 | 0 | 0 | 0 | 20 | 0 |
| agent | 2102 | 14 | 10 | 7 | 7 | 0 | 0 | 0 |
| agent | 2103 | 20 | 16 | 0 | 0 | 0 | 20 | 0 |
| agent | 2202 | 13 | 4 | 13 | 0 | 0 | 0 | 0 |
| agent | 2203 | 20 | 11 | 0 | 0 | 0 | 20 | 0 |
| agent | 2300 | 13 | 0 | 13 | 0 | 0 | 0 | 0 |
| agent | 2301 | 16 | 6 | 0 | 0 | 0 | 16 | 0 |
| agent | shell | 28 | 27 | 2 | 2 | 0 | 23 | 1 |
| member | 2001 | 7 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2002 | 7 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2003 | 7 | 0 | 7 | 0 | 0 | 0 | 0 |
| member | 2102 | 6 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2103 | 6 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2202 | 6 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2203 | 6 | 0 | 6 | 0 | 0 | 0 | 0 |
| member | 2300 | 5 | 0 | 5 | 0 | 0 | 0 | 0 |
| member | 2301 | 6 | 1 | 0 | 6 | 0 | 0 | 0 |

<details><summary>展开全部本地 ok 但无真实成功证据行（226 行）</summary>

| 行 ID | 路由 | 接口 | 分类 | 本地 state/Status | 证据类型 | 风险 |
|---|---|---|---|---|---|---|
| `agent-2001-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅真实业务错误 | ok/1 | business_error | 160 |
| `agent-2001-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2001-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2001-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2001-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2001-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2001-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2001-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2001-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2001-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2001-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2001-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 混合/未归类证据 | ok/2 | auth_noise,business_error | 60 |
| `agent-2002-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2002-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅真实业务错误 | ok/1 | business_error | 160 |
| `agent-2002-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2002-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2002-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2002-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2002-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2002-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2002-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2002-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2002-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2002-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2002-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 90 |
| `agent-2002-stat.stat` | `stat.stat` | `/Stat/GetBetData` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2003-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2003-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2003-account.list` | `account.list` | `/Member/GetMemberList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-info` | `info` | `/Member/GetPersonalSettingInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-monitor.betlist` | `monitor.betlist` | `/Monitor/GetRealBetList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2003-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2003-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2003-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2003-result` | `result` | `/DrawResult/GetResultList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-securityInfo` | `securityInfo` | `/Member/GetMemberSecurityInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2003-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2003-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2003-stat.stat` | `stat.stat` | `/Stat/GetBetData` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2102-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2102-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅真实业务错误 | ok/1 | business_error | 160 |
| `agent-2102-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2102-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2102-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2102-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2102-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2102-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2102-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2102-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2102-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2102-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2102-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 90 |
| `agent-2102-stat.stat` | `stat.stat` | `/Stat/GetBetData` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-2103-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2103-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2103-account.list` | `account.list` | `/Member/GetMemberList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-info` | `info` | `/Member/GetPersonalSettingInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-monitor.betlist` | `monitor.betlist` | `/Monitor/GetRealBetList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2103-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2103-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2103-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2103-result` | `result` | `/DrawResult/GetResultList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-securityInfo` | `securityInfo` | `/Member/GetMemberSecurityInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2103-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2103-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2103-stat.stat` | `stat.stat` | `/Stat/GetBetData` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2202-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/1 | business_error | 170 |
| `agent-2202-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅真实业务错误 | ok/1 | business_error | 160 |
| `agent-2202-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2202-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2202-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/1 | business_error | 165 |
| `agent-2202-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2202-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2203-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2203-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/1 | - | 160 |
| `agent-2203-account.list` | `account.list` | `/Member/GetMemberList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-info` | `info` | `/Member/GetPersonalSettingInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-monitor.betlist` | `monitor.betlist` | `/Monitor/GetRealBetList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2203-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2203-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2203-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-result` | `result` | `/DrawResult/GetResultList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-securityInfo` | `securityInfo` | `/Member/GetMemberSecurityInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2203-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2203-stat.stat` | `stat.stat` | `/Stat/GetBetData` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2300-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2300-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `agent-2300-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 仅真实业务错误 | ok/2 | business_error | 30 |
| `agent-2300-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `agent-2300-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.oddsreduce` | `setting.oddsreduce` | `/SettingOddsReduce/GetSettingOddsReduce` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-setting.other` | `setting.other` | `/SettingExtra/GetExtraSetting` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2300-stat.detail` | `stat.detail` | `/Stat/SellDetailInitial` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-2301-account.account_basic` | `account.account_basic` | `/Member/GetMemberSetting` | 完全无真实响应体证据 | ok/1 | - | 155 |
| `agent-2301-account.account_returnwater` | `account.account_returnwater` | `/Member/GetMemberQuickLimitWater` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2301-account.list` | `account.list` | `/Member/GetMemberList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2301-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2301-info` | `info` | `/Member/GetPersonalSettingInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2301-monitor.betlist` | `monitor.betlist` | `/Monitor/GetRealBetList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2301-monitor.companysellbet` | `monitor.companysellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/2 | - | 105 |
| `agent-2301-monitor.detail` | `monitor.detail` | `/Monitor/GetBetList` | 完全无真实响应体证据 | ok/2 | - | 110 |
| `agent-2301-monitor.sellbet` | `monitor.sellbet` | `/Monitor/GetSellOddsAndWater` | 完全无真实响应体证据 | ok/2 | - | 105 |
| `agent-2301-monitor.tiaopei` | `monitor.tiaopei` | `/Monitor/GetQuickOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2301-result` | `result` | `/DrawResult/GetResultList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2301-securityInfo` | `securityInfo` | `/Member/GetMemberSecurityInfo` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-2301-setting.basic` | `setting.basic` | `/SettingBasic/GetBasicSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2301-setting.betlimit` | `setting.betlimit` | `/SettingBetLimit/GetSetting` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2301-setting.odds` | `setting.odds` | `/SettingOddsWater/GetSettingOdds` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-2301-setting.oddsdrop` | `setting.oddsdrop` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | 完全无真实响应体证据 | ok/2 | - | 100 |
| `agent-shell-followbet.edit` | `followbet.edit` | `/FollowBet/GetFollowBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-followbet.log` | `followbet.log` | `/FollowBet/GetFollowBetLog` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-log.log` | `log.log` | `/SystemLog/GetNoticeLogs` | 仅真实业务错误 | ok/1 | business_error | 160 |
| `agent-shell-notice.notice` | `notice.notice` | `/Notice/GetNoticeList` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `agent-shell-profit_report.contribution` | `profit_report.contribution` | `/Report/GetContributionSummery` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-shell-profit_report.detail` | `profit_report.detail` | `/ProfitReport/GetReportBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-profit_report.ledger` | `profit_report.ledger` | `/ProfitReport/GetLedgerSummary` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `agent-shell-profit_report.list` | `profit_report.list` | `/ProfitReport/GetReportSummary` | 混合/未归类证据 | ok/1 | auth_noise,business_error | 110 |
| `agent-shell-profit_report.member_summary` | `profit_report.member_summary` | `/ProfitReport/GetReportMemberSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.detail` | `report.detail` | `/Report/GetReportBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.discount` | `report.discount` | `/Report/GetReportDiscountSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.discount_detail` | `report.discount_detail` | `/Report/GetReportDiscountBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.discount_member_summary` | `report.discount_member_summary` | `/Report/GetReportDiscountMemberSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.ledger` | `report.ledger` | `/Report/GetLedgerSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report.member_summary` | `report.member_summary` | `/Report/GetReportMemberSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report_sell.detail` | `report_sell.detail` | `/Report/GetSellReportDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report_sell.ledger` | `report_sell.ledger` | `/Report/GetSellLedgerSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-report_sell.list` | `report_sell.list` | `/Report/GetSellReportSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-subcompany.subcompany` | `subcompany.subcompany` | `/SubCompany/GetSubCompanyList` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-total_report.detail` | `total_report.detail` | `/Report/GetReportBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-total_report.ledger` | `total_report.ledger` | `/Report/GetLedgerSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-total_report.member_summary` | `total_report.member_summary` | `/Report/GetReportMemberSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.contribution` | `trading_backend_report.contribution` | `/TradingBackendReport/GetContributionSummery` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.detail` | `trading_backend_report.detail` | `/TradingBackendReport/GetReportBetDetail` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.ledger` | `trading_backend_report.ledger` | `/TradingBackendReport/GetLedgerReport` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.list` | `trading_backend_report.list` | `/TradingBackendReport/GetReportSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.member_summary` | `trading_backend_report.member_summary` | `/TradingBackendReport/GetReportMemberSummary` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `agent-shell-trading_backend_report.trading_backend_report` | `trading_backend_report.trading_backend_report` | `/TradingBackendReport/GetInit` | 完全无真实响应体证据 | ok/1 | - | 150 |
| `member-2001-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2001-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2001-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2001-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2001-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2001-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2001-waybet.track` | `waybet.track` | `/WayBet/GetTrackDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2002-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2002-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2002-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2002-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2002-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2002-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2002-waybet.track` | `waybet.track` | `/WayBet/GetTrackDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2003-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2003-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2003-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2003-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2003-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2003-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2003-waybet.track` | `waybet.track` | `/WayBet/GetTrackDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2102-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2102-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2102-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2102-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2102-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2102-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2103-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2103-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2103-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2103-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2103-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2103-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2202-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2202-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2202-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2202-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2202-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2202-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2203-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2203-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2203-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2203-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2203-waybet.draw` | `waybet.draw` | `/WayBet/GetDrawDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2203-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2300-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2300-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅真实业务错误 | ok/2 | business_error | 25 |
| `member-2300-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2300-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2300-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅真实业务错误 | ok/2 | business_error | 20 |
| `member-2301-betpackagelist` | `betpackagelist` | `/App/GetPackageBets` | 仅登录失效/锁定噪音 | ok/1 | auth_noise | 140 |
| `member-2301-history.date` | `history.date` | `/Member/GetBetDateSummary` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 95 |
| `member-2301-history.period` | `history.period` | `/Member/GetBetPeriodSummary` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 95 |
| `member-2301-waybet.double` | `waybet.double` | `/WayBet/GetDoubleDetail` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 90 |
| `member-2301-waybet.dragon` | `waybet.dragon` | `/WayBet/GetDragonDetail` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 90 |
| `member-2301-waybet.position` | `waybet.position` | `/WayBet/GetPositionDetail` | 仅登录失效/锁定噪音 | ok/2 | auth_noise | 90 |

</details>

## 结果文件

- 机器可读明细：`docs/daxin-map/schema-evidence-gaps.json`
- 本报告：`docs/daxin-map/schema-evidence-gaps.md`
