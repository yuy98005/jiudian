# RIZ-1496：游戏、玩法与系统设定枚举

识别 ID 时先看端点和游戏上下文，再看数值。`2001` 可以是英国赛车的 `GameId`，也可以是赛车族的「冠亚和」玩法号。两者不可互换。`GameType` 是游戏族编号，跟投彩种组和 `BalanceGroup` 也不是同一个维度。

## 接口对照

| 接口与参数 | 已核对的取值和含义 | 未验证 / 不可推导 |
| --- | --- | --- |
| `GET /Stat/GetBetData`，`marketTypeIds=2011&link=1` | **实测**：管理端 `GameId=2001` 的七条非空 `Data.Datas` 均返回 `MarketTypeId=2011`，`BetNo` 都在 `201101`–`201110` 内；赛车玩法字典 `PlayTypeId=2011` 为「冠军」。见 A、B。 | 不据此断定其他游戏的 `2011`、`link` 全量映射或真实端接受的其他序列化格式。 |
| `GET /Monitor/GetPageInit`，`MarketTypeIds=["2001","2002","2003"]&Link=guanyh` | **实测**：同一个英国赛车游戏上下文中，21 条 `Data.MainData.OddsData` 的 `MarketTypeId` 恰为 `2001/2002/2003`；字典对应「冠亚和 / 冠亚和大小 / 冠亚和单双」。这里是 **玩法号 JSON 数组**，不是三个游戏。见 A、B。 | 真实端对空、畸形值或跨族玩法号的处理未验证。 |
| `GET /SystemLog/GetOddsChangeData`、`GET /systemLog/GetSubCompanyAdjustOddsData`，`MarketType` | **实测请求**：两端均出现 `0`；公司接口另有 `2001`。**前端模板证据**：`0` 是「全部」，常规玩法选项来自 `GetPlayTypes` 的 `PlayTypeId`，所以赛车上下文中的 `2001` 为「冠亚和」。见 A、B、C。 | 两种值的公司样本均为空；一级代理样本 `0` 亦为空。未验证真实非空数据的排除效果。不把 `0` 当 `GameId` 或实际玩法号，也不把该字典套给分类玩法筛选。 |
| `GET /SystemLog/GetSystemSettingTypes` → `SystemSettingTypeId` | **实测字典**：管理端英国赛车返回下表 11 对。`GetSystemSettingData` 和操盘请求中均观测到 `SystemSettingTypeId=1`。见 A、B。 | 同一请求出现 `MarketType` 和 `SystemSettingTypeId`，不代表两者有映射。`GetOddsChangeData` 是否使用系统设定字段、其他游戏或角色是否共享字典，均未验证。 |
| `GET /Report/GetReportSummary`，`gameIds` | **已归档请求契约**：逗号分隔的 **GameId**，如 `gameIds=2001,2002`；此处的 `2001/2002` 分别选英国赛车和极速赛车。见 A、D；冻结版 sim 和 Go 的报表汇总解析均使用逗号分隔。 | 这里只确认汇总接口字段，不推广到其他报表明细接口。空值、非法 ID、重复值和别名的 sim/Go 一致性未验证。 |
| `GET /FollowBet/GetFollowBetList`，跟投彩种组 | **实测页面**：「高频彩 / 宾果彩」两组；扫页笔记记录「快乐彩属宾果彩」。见 A。 | 每个 `GameId` 的组别、接口里的组字段及编码未验证；不把快乐彩族观察直接扩成两款游戏各自的接口事实，不把其他族默认归入高频彩。 |

接口中观察到 `marketType` 与 `MarketType` 两种拼写（表单与请求样本）；这不证明所有端点都大小写无关。

## 系统设定字典：英国赛车，管理端

以下全部来自 **实测字典响应** B，不是按 UI 顺序编号。未列出的 ID 一律未验证；尤其 `11` 虽出现在归档前端「快速调赔」分支的请求赋值中，不在这份字典响应，不能补成通用字典项。

| `SystemSettingTypeId` | `SystemSettingTypeName` |
| --- | --- |
| 1 | 基本设定 |
| 2 | 独立控赔一级代理 |
| 3 | 水位设置 |
| 4 | 自动跳水设定 |
| 5 | 投注限制 |
| 6 | 自降赔率 |
| 7 | 一级代理设置 |
| 8 | 补货设定 |
| 10 | 杂项设定 |
| 13 | 外调公司补货 |
| 14 | 预警设置 |

## 九游戏与玩法查表

`GameId` / `GameType` 来自 **实测** `Global.ENABLE_GAMES`（A）。具体玩法、投注项和设置组复用 [九游戏目录](../data/game-catalog.json)，不另抄一份常量。查找顺序：`families.*.games[].id` → 同族 `bet_markets[].id` → `items[].bet_no` 及 `setting_group`。设置玩法组的 `setting_group` 也不是系统日志的 `SystemSettingTypeId`。

| `GameId` | `GameType` / 目录键 | 游戏 | 跟投彩种组 |
| --- | --- | --- | --- |
| 2001 | 1 / `racing` | 英国赛车 | 未验证 |
| 2002 | 1 / `racing` | 极速赛车 | 未验证 |
| 2003 | 1 / `racing` | 飞艇 | 未验证 |
| 2102 | 2 / `ssc` | 时时彩 | 未验证 |
| 2103 | 2 / `ssc` | 极速时时彩 | 未验证 |
| 2202 | 3 / `keno` | 快乐彩 | 实测笔记标注本族为宾果彩；单游戏绑定未单独验证 |
| 2203 | 3 / `keno` | 极速快乐彩 | 同族；单游戏绑定未验证 |
| 2300 | 4 / `k3` | 快三 | 未验证 |
| 2301 | 4 / `k3` | 极速快三 | 未验证 |

## 本地共源状态

源码以冻结集成提交 `a5b63caa6613cb8c6032b71e7e156ce6384754c0` 为准：

- Go 的 `tools/import_catalog.py:gen_sql` 从九游戏目录生成 `game_settings` 和以 `(game_id, bet_no)` 为键的 `bet_item_setting_map`；`daxin-server/internal/monitor/page.go:pageData` 在 `m.game_id` 之内用 `m.bet_market_id` 过滤，并不把 `MarketTypeIds` 作为 `GameId`。
- sim 的 `shared/sim.py:_agent_2001_handicap_odds` 已读取同一目录来映射 B–I 盘赔率；但是 `api_monitor_init`、`api_stat_get_bet_data` 的玩法元数据仍由赔率蓝图/本地赔率行提供，`shared/reporting.py:selected_games` 查本地 `GAME_CONFIGS`。`GetSystemSettingTypes` 的共享分派仍为空列表，不等于公司端实测字典。
- 因此目前只有部分共源，**未达到整单「sim 与 Go 同表或同生成物」**。后续应复用九游戏目录的键与生成链，只把已验证映射纳入共源数据；系统设定字典保留游戏/角色范围，未验证的跟投组不生成业务默认值。独立验收至少覆盖 `gameId=2001` 与 `MarketTypeId=2001` 的数值碰撞、`2011` 冠军、`0` 不作为玩法号，以及报表多游戏单独过滤。

## 证据索引

- A：`capture-evidence/real-site-survey-20261216/notes.md`，管理端第 2–5、10、15 节及代理端差异。只引用接口和枚举，不转录账号、会话或财务数据。
- B：`capture-evidence/local-verification/coordinator/RIZ-1288/real-admin-consolidated/capture-digest.json`，条目 `RIZ-1288-01-stat-current-nonzero`、`RIZ-1288-03-oddslog-filters-classification-dictionary`、`RIZ-1278-10-monitor-handicap-open-labels`。字典与玩法行按索引的内容哈希复核。
- C：冻结版 `daxin-frontend/webroot/g/Htmls/OddsLog/oddslog.html` 的 `tpl_marketType` / `tpl_SysSettingTypeId` 和 `Scripts/OddsLog/oddslog.js`；静态模板不替代真实非空响应。
- D：[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) 的原始请求摘要，和 [九游戏验收](admin-game-entries-riz-1327.md) 中的报表实际点击对照。
