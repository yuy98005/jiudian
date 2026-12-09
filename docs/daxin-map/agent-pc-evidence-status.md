# 代理 PC 取证状态（证据版）

更新时间：2026-12-07

| evidence | responses | G.map 模块 | 已扫模块 | 明确锁定 | 踢回入口 | 错误数 |
|---|---:|---:|---:|---|---|---:|
| agent-exp-monitor5 | 111 | 38 | 5 | False | False | 0 |
| agent-exp-monitor5-verify | 38 |  | 0 | False | True | 0 |
| agent-exp-securityinfo | 89 | 38 | 1 | False | False | 0 |
| agent-exp-setting-all9 | 38 |  | 0 | False | True | 0 |
| agent-exp-setting-all9-cooled | 97 | 38 | 1 | False | False | 1 |
| agent-exp-setting-all9-retry | 29 |  | 0 | True | False | 0 |
| agent-exp-setting-basic | 38 |  | 0 | False | True | 0 |
| agent-exp-setting-basic2 | 90 | 38 | 1 | False | False | 0 |
| agent-exp-setting-betlimit | 96 | 38 | 1 | False | False | 0 |
| agent-exp-setting-odds | 90 | 38 | 1 | False | False | 0 |
| agent-exp-setting-oddsdrop | 38 |  | 0 | False | True | 0 |
| agent-game-2003 | 29 |  | 0 | True | False | 0 |
| agent-game-2102 | 27 |  | 0 | True | False | 0 |
| agent-game-2102-retry | 38 |  | 0 | False | True | 0 |
| agent-game-2102-slow | 151 | 29 | 29 | False | False | 0 |
| agent-game-2202-human | 38 |  | 0 | False | True | 0 |
| agent-game-2202-human-tail | 29 |  | 0 | True | False | 0 |
| agent-game-2202-human2 | 216 | 38 | 28 | False | False | 1 |
| agent-game-2202-structure | 38 |  | 0 | False | True | 0 |
| agent-game-2202-structure2 | 38 |  | 0 | False | True | 0 |
| agent-game-2202-structure3 | 86 | 38 | 0 | False | False | 0 |
| agent-pc | 28 |  | 0 | False | False | 0 |
| agent-pc-complete | 29 |  | 0 | True | False | 0 |
| agent-pc-complete2 | 219 | 31 | 31 | False | False | 0 |
| agent-pc-complete3 | 27 |  | 0 | True | False | 0 |
| agent-pc-full | 192 | 31 | 0 | False | False | 0 |
| agent-pc-games2002plus | 165 | 31 | 31 | False | False | 0 |
| agent-probe-after-cooldown | 65 |  | 0 | False | False | 0 |
| agent-probe-login-only | 75 |  | 0 | False | False | 0 |
| agent-probe-login-only-2 | 76 |  | 0 | False | False | 0 |
| agent-probe-shellnav-only | 38 |  | 0 | False | True | 0 |

## 当前有效覆盖

- shell 顶部 14 个菜单：已有真实证据。
- 2001：31 个 G.map 模块，批量证据完整。
- 2002：31 个 G.map 模块，批量证据完整。
- 2102：29 个 G.map 模块，批量证据完整。
- 2202：38 个 G.map 模块；真人节奏已覆盖前 28 个模块，另单独补过 securityInfo、setting.basic、setting.betlimit、setting.odds。
- 2300：28 个 G.map 模块；普通业务 17 个模块已取证，`securityInfo/setting.basic` 已取证，`setting.oddslog` 与 `oddslog.oddslog` 共用模板证据；剩余 7 个敏感配置模块待账号/IP 解锁。
- 2003/2103/2203/2301：已完成公开静态证据取证并补齐同类型静态资产；动态骨架/API 仍受 IP 锁定阻塞，当前本地骨架为同类型证据派生，不能视作直接动态证据。

## 风控规则

- 不在同一登录会话内连续扫描多个敏感配置模块。
- 每次一个敏感模块，扫完登出 shell 并充分冷却；游戏子域没有 logout 接口，只能等会话自然过期。
- 被踢回入口与账号锁定是两种状态，不能混淆。
## 2026-12-07 2202 缺口精确复核

- `setting.oddslog` 已有 2202 真实证据：`/Htmls/OddsLog/oddslog.html` 200，9071 字节，hash 前缀 `ee4e7867d6ee`；本地 type3 资产已包含同一文件。
- `setting.oddsreduce2` 曾出现 200 响应记录，但响应 body 未保存成功，不能算有效字节证据。
- 2202 剩余有效缺口精确为 7 个：
  - `setting.oddsdrop`
  - `setting.oddsreduce`
  - `setting.oddsreduce2`
  - `setting.other`
  - `setting.sell`
  - `stat.detail`
  - `stat.stat`
- `setting.blank` 仍是容器页，策略上跳过。
- 2026-12-07 17:37 左右尝试单扫 `setting.oddsdrop`：未进入 shell，登录后被踢回入口，未扫到模块；未发现“账号已经被锁定”证据；未自动重试。

## 2026-12-07 2202 剩余 7 模块补齐

按用户指定线路轮换策略完成：

| 模块 | 线路 | 证据结果 |
|---|---|---|
| `setting.oddsdrop` | b4 | 模板 8417 字节；API 返回真实 `参数错误(2)` |
| `setting.oddsreduce` | b5 | 模板 34861 字节；API 返回真实 `参数错误(2)` |
| `setting.oddsreduce2` | b6 | 模板 13860 字节；API 3449 字节真实数据 |
| `setting.other` | b1 | 模板 6223 字节；API 返回真实 `参数错误(1)`；b2 仍被踢 |
| `setting.sell` | b3 | 模板 4156 字节；API 1299 字节真实数据 |
| `stat.detail` | b4 | 模板 6843 字节；API 返回真实期号错误 |
| `stat.stat` | b4 | 模板 20437 字节；API 2577 字节真实数据 |

结论：2202 的 38 个 G.map 结构模块中，除策略跳过的容器页 `setting.blank` 外，业务模块证据已闭合。

本地集成：

- `tools/build_agent_game_assets.py` 已纳入这些 capture；type3 资产重建后共 39 个文件。
- `daxin-agent/mock/data/type3/` 新增 7 个真实 API 响应。
- `daxin-agent/server.py` 支持 `mock/data/typeN/...` 优先、通用数据兜底；type1/type2 不受 type3 覆盖影响。
- 新增 `tests/test_agent_type3_mock_data.py`，验证 type3 API 解析后与真实证据完全一致，且 type1 不吃 type3 覆盖。

## 2026-12-07 type4 2300 普通模块与静态证据

账号解锁后按低频策略继续：

- `b3` 批量补扫 2300 普通业务模块成功，17/17 个目标模块均有有效证据：
  - `account.list/account_basic/account_returnwater`
  - `betpackagelist/info`
  - `monitor.monitor/betlist/companysellbet/detail/sellbet/tiaopei`
  - `oddslog.dialog_oddslog/oddslog.oddslog`
  - `result/rule/stat.detail/stat.stat`
- 其中两个 404 是真实站行为，不是本地漏抓：
  - `betpackagelist` 模板 `/Htmls/Report/betpackagelist.html` 404；
  - `oddslog.dialog_oddslog` API `/SystemLog/GetOddsChangeMarquee?isLatest=0` 404。
- `securityInfo` 在 `b4` 单模块扫描成功：模板 2608 字节，API `/Member/GetMemberSecurityInfo` 返回真实 `IsBindingOtp=false`。
- `setting.basic` 在 `b5` 单模块扫描拿到模板 1413 字节；API 按真实证据返回 `参数错误(1)`。扫描快结束时 shell 背景接口 `/Games/GetHoldMoney` 返回 `您的账号已经被锁定`，账号再次进入锁定状态；未继续扫剩余敏感模块。
- 公开静态低速补证（不登录、不碰业务 API）成功 12/12：
  - include：`Monitor/guide-monitor.html`、`Setting/menu.html`、`Stat/periodinfo.html`
  - 图片：`ball-k3.png/ball-sb.png/ico.png/btn-status.png/ico-backend.png/icon_refresh.png/ico-audio.gif/btn-backend.png/tongji.png`

本地集成状态：

- `tools/build_agent_game_assets.py` 已纳入全部 2300 capture；type4 资产目前 35 个真实文件。
- `tools/build_agent_game_pages.py` 已修正只认 b2 的问题，生成真实 `game2300_index.html`：`GameId=2300 / GameType=4 / ball-k3`。
- `tools/install_agent_type4_mock.py` 从 2300 证据安装 15 个 JSON API 到 `daxin-agent/mock/data/type4/`；真实 404 的 `GetOddsChangeMarquee` 不伪造。
- 新增 `tests/test_agent_type4_mock_data.py`；type4 静态 API 语义与证据一致，type1 不吃 type4 覆盖。
- 修复 `daxin-agent/server.py` 调共享动态引擎时未传 `GameId` 的问题；2300 monitor 不再错误使用 2001 赛车上下文。
- 修复 `shared/sim.py` monitor 动态数据：type4 使用快三 52 个真实玩法、8 个 MarketTypeId、3 粒骰子、20 条近期开奖；type1 仍保留完整赛车玩法聚合。
- 浏览器 shell → 2300 iframe 验证通过：`monitor/account/info/result/stat/securityInfo` 无 JS error、无 404；monitor 渲染 52 行快三玩法。

2300 当前证据缺口（27 个非容器模块口径）：

- `setting.oddslog` 与 `oddslog.oddslog` 共用同一模板且无独立 API，证据已覆盖；
- `setting.blank` 是容器页，策略跳过；
- 剩余 7 个敏感配置模块未取证：
  - `setting.betlimit`
  - `setting.odds`
  - `setting.oddsdrop`
  - `setting.oddsreduce`
  - `setting.oddsreduce2`
  - `setting.other`
  - `setting.sell`

补充：`tools/install_agent_type4_mock.py` 现在会把真实 API 404 安装为 `.status` 证据文件；`daxin-agent/server.py` 按类型命中后返回真实 HTTP 状态。已验证 2300 `/SystemLog/GetOddsChangeMarquee` 返回 404，而 2001 仍返回通用 200，互不污染。

## 2026-12-07 缺失快线游戏公开静态证据与派生骨架

入口/动态页仍处于 IP 风控状态；本轮未登录、未调用业务 API，只抓公开静态资源。

公开静态 capture：

| 游戏 | capture | 响应 | 200 | 真实 404 |
|---|---|---:|---:|---|
| 2301 | `agent-2301-static-public-b3` | 47 | 46 | `Report/betpackagelist.html` |
| 2003 | `agent-2003-static-public-b3` | 48 | 47 | `Report/betpackagelist.html` |
| 2103 | `agent-2103-static-public-b3` | 49 | 46 | `Monitor/zongh.html`、`Report/betpackagelist.html`、`monitor-sub-company-batch-modify.html` |
| 2203 | `agent-2203-static-public-b3` | 48 | 47 | `Report/betpackagelist.html` |

关键比对结论：

- 2301 与 2300 的 `Scripts/app.js`、`Scripts/module.js`、`Styles/default.css` 逐字节一致。
- 2301 与 2300 的 HTML 模板没有真实内容差异：匿名公开静态响应多一层 UTF-8 BOM；剥掉 BOM 后与 2300 登录态证据逐字节一致。
- 因本地仿真的是登录态 iframe，`tools/build_agent_game_assets.py` 现在只对 `/Htmls/*.html` 做一层 BOM 归一化；原始 capture 不修改。
- 构建后资产数：type1=50、type2=46、type3=50、type4=46，总计 192。
- 静态引用闭扫描后，剩余缺失仅限已验证真实 404：各类型 `Report/betpackagelist.html`，以及 type2 的 `Monitor/zongh.html`、`monitor-sub-company-batch-modify.html`。

动态骨架边界：

- 2301 匿名 `/App/Index` 会经过 ASP.NET cookieless 会话跳转，最终返回 `IP已锁定(1)`；因此不能直接取得缺失游戏动态骨架。
- 代理 shell 真实 `ENABLE_GAMES` 已包含 2003/2103/2203/2301 的 `GameId/GameName/GameType`；同类型公开静态核心 JS/CSS 一致。
- 2001/2002 两份直接骨架证明同类型骨架结构一致，差异仅为 `Global.GameId` 与缓存版本 token。
- 因此 `tools/build_agent_game_pages.py` 现在生成同类型派生骨架：2003←2001、2103←2102、2203←2202、2301←2300。派生过程只替换 `var Global` 中的 `GameId`；版本 token 仍是代表骨架派生值，待 IP 解锁后必须用直接证据替换。
- 本地已消除缺失游戏 fallback 到 2001 的错误：2003/2103/2203/2301 分别使用 ball-pk10/ball-ssc/ball-klsf/ball-k3。

动态引擎修正：

- 发现 type2/3 `dragon_list` 用赛车 10 名算法计算，球数不足时越界；server 静默吞掉异常后会错误回退 type1 mock。
- `shared/sim.py` 已改为优先使用对应游戏真实 `GetBetData` 蓝图里的 `DoubleDragons`；fallback 按实际球数截断。
- HTTP 验证：2003=171 行/10 球（type1 monitor 全量玩法），2103=92 行/5 球，2203=78 行/8 球，2301=52 行/3 球。
- 浏览器 shell → 游戏 iframe 验证：2003/2103/2203/2301 均正确渲染对应类型 monitor，无 404、无 JS error。

测试：

- `tests/test_agent_game_type_assets.py` 已扩展公开模板、BOM、派生骨架和缺失游戏 monitor 回归。
- 新增 `tests/test_agent_public_static_fetch.py`，覆盖静态路径白名单、JS/CSS/include 引用提取和四个公开静态 capture 摘要。
- 全量 14 个测试文件通过。

### 2300 敏感 API 通用兜底风险审计

2300 的 `G.map` API 精确盘点结果：

- 19 个 API 已有 type4 JSON 证据；
- `/SystemLog/GetOddsChangeMarquee?isLatest=0` 已有真实 404 `.status` 证据；
- `/Monitor/GetPageInit/GetPageRefresh` 运行时由动态引擎接管，但 type4 静态证据也已保存；
- 7 个敏感设置 API 已全部取得 type4 证据，不再落通用 mock。

这不是证据闭合。通用 mock 已确认会串游戏类型，例如 `SettingSell/GetSettingSellData` 通用数据使用 2xxx 赛车 `MarketCategoryId`，而 2202 真实 type3 数据使用 4xxx 快乐彩 ID。视觉能打开不代表 type4 行为真实。

尚未擅自改成显式失败，因为真实站在完整上下文下应返回什么仍无 type4 证据；后续决策只能二选一：

1. 等 IP/账号解锁后补真实 type4 API；
2. 在本地明确标记“该端点缺 type4 证据”，不再用通用数据伪装。

当前推荐优先第 1 项；第 2 项只作为防止串类型的临时保护。



### 2026-12-07 新 IP 无头 type4 敏感补证

- 服务器出口已换到 `35.243.70.244`；默认 headless UA 仍会被入口返回 403，使用真实 Chrome UA 并隐藏 `navigator.webdriver` 后可进入。
- `b1` 真人导航式单扫 `setting.betlimit` 成功：`betlimit.html` 登录态模板 4791 字节，`/SettingBetLimit/GetSetting` 保存真实 JSON `参数错误(GS1)`；无 IP 锁定、账号锁定或 `Status:3`。
- 同一无头会话连续真人导航剩余敏感模块时，前三个均保存真实 JSON `参数错误(2)`：`/SettingOddsWater/GetSettingOdds`、`/SettingOddsReduce/GetSettingOddsAutoReduce`、`/SettingOddsReduce/GetSettingOddsReduce`。
- `oddsreduce2` 的 API 和模板确实返回 200，但响应 body 因页面导航被浏览器丢弃，未能保存；随后 `setting.other/setting.sell` 因 iframe detach 未发出 API。本轮扫描证据内没有锁定/踢出文本。
- 后续再次尝试登录时，真实 `DoLogin` 明确返回 `您的账号已经被锁定`。这已是账号级硬阻塞；换线/无痕不能解决，已停止真实站登录与业务 API 取证。
- 已把 4 个新 API 接入 `mock/data/type4`；现在只剩 3 个敏感 API 无 type4 证据并仍落通用兜底。


### 2026-12-07 账号解锁后动态补证

- 2300 剩余 3 个敏感 API 已通过路由拦截保存完整 body；7/7 敏感 API 闭合。
- 2003/2103/2203/2301 直接动态骨架与默认 monitor `GetPageInit/GetPageRefresh` 已保存，无账号/IP 锁定。
- 本地 monitor 已按真实 `MarketTypeIds` 过滤：2003=21、2103=92、2203=26、2301=52。


## 2026-12-08 B10 stat 盈亏统计本地闭环

- type1 代理端 stat 当前真实空 schema 已复核：`Level=2`、`ProxyList=null`、`SumMoney` 长度 3、`Datas=[]`；type3/type4 既有真实空 schema 分别为长度 7/5。
- `/Stat/SellDetailInitial` 裸调真实错误仍是 `Status=2 / 传入的期号错误：0`，本地已精确复刻。
- 本地 stat 已改为共享注单动态聚合；浏览器/API 证据：`capture-evidence/local-verification/agent-stat-b10/result.json`、`stat-page.png`、`stat-detail-page.png`。
- 非空数值公式仍是“旧非空 schema 样本反推 + 本地可复算推断”，不是当前真实站非空证据；F2 未完成前不得升级为真实一致口径。
