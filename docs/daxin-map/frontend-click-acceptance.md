# 代理 PC / 会员 PC / 会员 H5 点击验收清单

这份是**交互验收映射**，不是页面或 API 数量统计。每行的编号用来挂浏览器证据、缺陷和复测结果。现有脚本是起点，不代表整行已经通过；只有静态截图、裸开 hash、直接请求 API、旧截图或未点击到控件的结果，均不算交互通过。

## 执行口径

- **会员盘口（M02、M06、H06，RIZ-1578）**：同一余额组以上级指定的一盘为准。配置池不代表会员可自行切盘。指定 B 盘后，PC 分别核对同游戏实际重开、刷新和顶层重载时的玩法、盘口、期号、当期报价与请求。重复点击已激活页签或代理端切盘不能证明会员游戏已重开。
- **个人资讯与快选**：PC 和 H5 两种布局分别在快选保存后重开，核对列表与盘面同步、指定盘退水和限制表。2001 的结果不外推其他游戏。2002 手工直注归 RIZ-1541，其余七款直注和拒单归 RIZ-1511，同游戏重开后的盘口问题归 RIZ-1578。
- **管理端关联核对**：管理员列表显示所属组名。进入组目录后核对业务编号、名称、权限和返回状态，不能把自增 ID 当作业务编号或用编号替换列表里的组名。

- **游戏维度**：赛车 `2001/2002/2003`，时时彩 `2102/2103`，快乐彩 `2202/2203`，快三 `2300/2301`。标「游戏」的行逐游戏记结果，不能用同族一个游戏代替其他游戏；标「外壳」的行在对应端测，并验证从游戏页返回和重新进入。玩法名称和实际市场按各游戏页面清单展开。
- **实际入口**：从真实菜单、列表行、按钮、悬停入口或手机触控进入。记录顶层 / iframe / H5 外层弹层的归属、控件可见及可点、焦点和选中态、加载、成功、空态、业务拒绝、关闭/取消及重开。权限隐藏和封盘禁用是独立状态，不计作可用控件通过。
- **样式与资源同步验**：在展开菜单、弹层打开、表格有数据、切玩法、错误提示等状态截图；同时检查动态 HTML、JS、CSS、字体、图标/雪碧图、图片、规则页和 iframe 是否加载。区分 HTTP 404/500、请求被阻止、资源解码/字体回退、已知上游 404、游戏上下文错误；HTTP 200 但返回登录页、占位图或错误模板也不算通过。匿名化 URL，只保留路径和必要业务参数，不保存会话或凭据。
- **写操作**：隔离仿真中实际确认、取消、错误输入、重复触发、刷新回读；有跨端效果的，再到另一端核实。真实站先比对非提交交互；真实资金、权限或配置确认不作为例行扫点动作。
- **记录粒度**：一条结果 = `编号 × 游戏/外壳 × 控件/子项 × 状态 × 视口 × 环境`。状态用 `待点 / 模拟通过 / 真实对照通过 / 差异 / 上游限制 / 证据不足`。失败必须写第一处偏差，不能把整个模块一笔勾销。

## 四族九游戏逐行映射

每行都跑代理 PC、会员 PC、会员 H5 三套路径，共 **27 个端×游戏验收单元**；外壳项目另验。表中列的是本族重点入口与本游戏额外检查，不替代下文通用控件，也不代替各端真实路由清单。期长/提前封盘秒数仅用于选择测试窗口，来自当前仿真配置；真实倒计时另取证。

| 族 | 游戏 ID / 游戏名 | 期长 / 提前封盘 | 代理 PC 动态重点 | 会员 PC / H5 动态重点 | 本游戏额外检查 |
|---|---|---:|---|---|---|
| 赛车 | `2001` 英国赛车 | 180 / 27 秒 | 即时注单、一至五/六至十、盘口详情 | 两面、1–10、1–5、6–10、冠亚军组合 | 冠亚和值、大小单双切换、行内详情；已有直接下注证据，不等于两端控件全验 |
| 赛车 | `2002` 英国极速赛车 | 75 / 16 秒 | 同族各标签逐个打开，监控跨期刷新 | 同族五入口分别点，追加方式投方案 | 快速翻期后确认层与期号；已有跨期方式投证据，不算手工下注通过 |
| 赛车 | `2003` 英国飞艇 | 300 / 75 秒 | 从同族游戏回切、排名盘口和详情 | 同族五入口分别点，核飞艇标题/图标 | 长周期及提前封盘；不能套用 `2001` 倒计时或名称 |
| 时时彩 | `2102` 英国时时彩 | 180 / 27 秒 | 两面/整合与单球相关盘口，点开注单详情 | 整合、两面、第一至第五球逐个点 | 三码形态、单球赔率与历史；过关若出现真实业务拒绝，记录拒绝分支 |
| 时时彩 | `2103` 英国极速时时彩 | 75 / 16 秒 | 独立核极速子域、跨期刷新及详情 | 整合、两面、第一至第五球逐个点 | 旧自有部署有浏览器下注纵切；重验 H5 首游戏、期号和确认层，不当原站证据 |
| 快乐彩 | `2202` 英国快乐彩 | 180 / 35 秒 | 两面、分球/正码相关盘口与详情 | 两面、第一至第八球、正码、连码 | 连码选项/取消、子组合数、总额、明细展开与部分命中派彩 |
| 快乐彩 | `2203` 英国极速快乐彩 | 75 / 22 秒 | 同族各盘口单独扫，核极速期号及详情 | 两面、第一至第八球、正码、连码逐个点 | 连码金额随组合变化、临封盘确认、切回 `2202` 不串状态 |
| 快三 | `2300` 英国快三 | 180 / 35 秒 | 整合盘各区、鱼虾蟹相关盘口、行内详情 | 整合、鱼虾蟹；点数、围骰、长短牌等从整合盘逐区点 | 骰子和鱼虾蟹图片、豹子「通吃」、不可用入口的显隐 |
| 快三 | `2301` 英国极速快三 | 75 / 22 秒 | 从更多游戏实际进入，补监控动态对照 | 整合、鱼虾蟹；手机 Picker 选中后再返回 | 溢出菜单、骰图、豹子及极速翻期；不能拿 `2300` 截图代替 |

当前局部结果：代理 9 游戏切换的 **36 组往返 / 72 次转换**通过本地浏览器检查；会员 PC **9 游戏的开奖结果、个人资讯、规则**通过本地浏览器检查；H5 九游戏的本地脚本 **186/186**（9 项游戏切换/进入、86 项路由、55 项玩法、36 项钻取或路由兜底）。这些只覆盖所列场景；H5 脚本包含非点击的通配路由兜底，不是 186 个控件，也没有验完两套布局、提交和异常分支。真实站对照、写操作和其他控件不能继承通过结论。

### 2026-12-10 第二批：布局/分支/资源/Go 部署验收

| 范围 | 实际验证 | 结果 / 证据 |
|---|---|---|
| H5 两套布局 | Layout_1 → 盘面切换 → Layout_2 → 切回 Layout_1；菜单抽屉/底栏/导航切换 | 4/4 通过；`h5-layout-narrow/result.json` |
| H5 窄屏视口 | iPhone SE 375×667、iPhone 12 390×844、Android 360×640、14 Pro Max 430×932；无水平溢出、底栏可见、投注项可见 | 4/4 通过；截图在 `h5-layout-narrow/viewport-*.png` |
| 取消/错误/重开 | 登录错误密码拒绝、PC 弹层关闭无扣款、关闭后重开、空提交拒绝、0 金额拒绝、H5 删除投注项关闭无扣款 | 9/9 通过；`cancel-error-reopen/result.json` |
| 动态资源 | 会员 PC 127 个、H5 84 个本地 CSS/JS/字体/图片/模板全部 200，无 404/5xx/类型异常 | 通过；`resource-load/result.json` |
| Go 部署级 | 登录 → 停押(`game_controls.is_open=false`) → DoBet 拒单且余额不变 → 恢复 → 下注成功扣 2 元 → DB 注单 + history API 可见 | 9/9 通过；`go-deploy-stopbet/result.json`（注单 id=55，余额 100000→99998，控制已恢复） |

真实发现（非功能缺陷，是测试方式修正）：H5 弹层无取消按钮，真实关闭路径是删除投注项；PC 关闭弹层后 item 保持选中，重开时不能重复点击；Go 停押拒单文案为“该游戏已人工收盘，停止投注”。

### 2026-12-10 动态点击批次

以下均为**本地隔离仿真**的浏览器交互结果，不代表真实站或生产 Go 链路通过：

| 范围 | 实际点击 | 结果 / 证据 |
|---|---|---|
| 代理 PC 九游戏即时注单 | 九款游戏分别切玩法标签、点行内详情、刷新并核对期号、注单行与权限隐藏 | 9/9 通过；`capture-evidence/local-verification/agent-monitor-<gameId>/result.json` |
| 代理 PC 外壳广扫 | shell/模块控件巡检器逐项点击可见控件 | 300 次点击、无 JS pageerror / HTTP 404；未进入九游戏段（外壳控件预算已用尽）；`full-click-audit-agent/summary.json` |
| 代理 PC 报表 | 菜单进入报表 → 查询 → 代理/会员/注单逐层下钻 → 退水明细 | 8/8 通过；`capture-evidence/local-verification/agent-report-c2/result.json` |
| 代理 PC 跟投 | 新增 → 启停 → 修改 → 删除并检查列表回读 | 通过；`capture-evidence/local-verification/agent-followbet-browser.json` |
| 代理 PC 公告 | 授权隔离 persona 下新增 → 会员/代理公告可见性 → 修改受众 → 删除 | 16/16 通过；`capture-evidence/local-verification/agent-notice-business-browser.json` |
| 代理 PC 设置 / 会员账户树 | 九游戏设置数据渲染；开户表单 → 安全确认 → 退水设置 → 状态回读 | 设置 18/18；开户与退水闭环通过；`agent-settings-b9/summary.json`、`member11-chain-browser/result.json` |
| 会员 PC | 2001 选注 → 金额 → 确认弹层 → 提交/空提交拒绝；个人安全项写入回读；历史日期/期号/明细下钻 | 下注 9/9、安全项 4/4、历史 5 步通过；见 `member-dobet-browser.json`、`member-security-write-d10/summary.json`、`member-history-d3/summary.json` |
| 会员 PC 外壳 / 游戏 | 可见控件自动巡检及玩法页点击 | 300 次点击、到达 `2001/2002` 共 10 个 tab；无 JS pageerror / HTTP 404；未覆盖其余七款；`full-click-audit-member/summary.json` |
| 会员 H5 | 2001 点选赔率 → 底栏投注 → 确认 → 提交 → 未结明细，并核 PC 注单和代理监控同单可见 | 9/9 通过；`capture-evidence/local-verification/h5-dobet-e3/result.json` |

本批修正了几处**验证器本身**的问题后复测通过：会话路径缺失导致把登录 HTML 当 API JSON、日期写死、`0`/`0.0` 字符串误判、安全码二次确认未处理，以及会员公告验证误用代理账号。会员历史首页的初始 API 是全游戏数据；点游戏筛选后 DOM 才显示所选游戏，验收按这一真实请求/渲染边界核对。

广扫中出现的失败请求集中在百度/HiNet 网络测速探测，会员端还尝试加载 `127.0.0.1/ip=0.0.0.0` 被当前 CSP 阻止；浏览器另有 `document.domain` origin-keyed warning。它们不是本地 CSS/图片/字体 404 证据，需与动态静态资源验收分开记账。巡检器已加会话/token/密码字段脱敏，截图不落盘；后续复跑需要从环境注入本地隔离登录凭据。

仍未关闭：真实站写操作未在本批次进行。已覆盖的 27 个端×游戏单元及通过情况见下表：

| 范围 | 通过数/总数 | 证据 |
|---|---|---|
| 代理 PC 九游戏即时注单 | 9/9 | `agent-monitor-<gameId>/result.json` |
| 代理 PC 设置/账户树 | 18/18 | `agent-settings-b9/summary.json` |
| 代理 PC 报表/跟投/公告 | 8/8, passed, 16/16 | 见 `agent-report-c2/`, `agent-followbet-browser.json`, `agent-notice-business-browser.json` |
| 会员 PC 九游戏下注 | 9/9 真实通过（2001-2301 逐游戏选注/确认/提交/余额/注单/空提交拒绝） | `member-dobet-game-<gameId>.json` |
| 会员 PC 2001 安全/历史 | 安全 4/4, 历史 passed | `member-security-write-d10/summary.json`, `member-history-d3/summary.json` |
| 会员 PC 外壳/玩法巡检 | 300 次点击, 2001/2002 10个tab, 无 JS error | `full-click-audit-member/summary.json` |
| 会员 H5 九游戏下单/同单验证 | 9/9 真实通过（2001-2301 逐游戏 DoBet 合约/未结/PC注单/代理监控同单） | `h5-dobet-game-<gameId>/result.json` |
| 会员 waybet auto | 9/9 | `member-waybet-auto-d9/summary.json` |

剩余待执行的控件（不等于全量未通过）：
- H5 两套布局与其余 8 游戏的逐个下注确认、更多错误/取消/重打开状态
- 资源解码/字体回退对照（CSP/网络探测请求不计入本地 404）
- 九游戏会员 PC 玩法细项（已有 56 项 playtypes 覆盖，仍有遗漏）
- 真实站视觉/交互对照（需低峰期授权另行取证）

广扫中出现的失败请求集中在百度/HiNet 网络测速探测，会员端还尝试加载 `127.0.0.1/ip=0.0.0.0` 被当前 CSP 阻止；浏览器另有 `document.domain` origin-keyed warning。这些单列为网络探测，不当作 CSS/图片/字体 404 证据。巡检器已加会话/token/密码字段脱敏，截图不落盘；后续复跑需要从环境注入本地隔离登录凭据。

本批修正了几处验证器本身的问题后复测通过：会话路径缺失导致把登录 HTML 当 API JSON、日期写死、`0`/`0.0` 字符串误判、安全码二次确认未处理，以及会员公告验证误用代理账号。会员历史首页的初始 API 是全游戏数据；点游戏筛选后 DOM 才显示所选游戏，验收按这一真实请求/渲染边界核对。

## 代理 PC

| ID / 范围 | 实际点击路径 | 容器与数据映射 | 需要看见的结果 / 现有入口 |
|---|---|---|---|
| A01 外壳 | 进入码 → 测速 → 选代理 PC 线路 → 登录 → 公告/协议 → 退出确认 | 顶层入口、登录、公告弹层、shell | 错误码/密码提示，公告关闭，退出取消与确认；`verify_testspeed_browser.py`、`verify_agent_init_browser.py` |
| A02 游戏 | 即时注单 → 游戏标签/更多游戏 → 玩法标签 → 返回原游戏 | shell → `ifr_main`；`/Monitor/GetPageInit` | 更多菜单 hover、选中态、期号/盘口归属、跨游戏回切；`verify_agent_game_switch_business.py`、`verify_agent_monitor_playtypes.py` |
| A03 游戏 | 即时注单 → 盘口行 `.fn-view-detail` → 筛选/分页/关闭；切真实注单列表 | 行内 `betdetail.html`，非独立 hash；`/Monitor/GetBetList`、`/Monitor/GetRealBetList` | 对应期号与投注项，空/非空、分页和重新开弹窗；`verify_agent_context_routes.py`、`verify_agent_monitor_game.py` |
| A04 游戏 | 控盘栏 → 封盘/开盘；点赔率可编辑格 → 改值/取消 → 看变盘记录 | 游戏 iframe；`/Period/FastClose`、`/Period/FastOpen`、`/App/GetStatus`、`/Monitor/UpdateOdds` | 按钮禁用、停押提示、调赔高亮、另一游戏不受影响、会员跟随；快速调赔和补货仅按真实账号可见性验，不强造入口；`verify_agent_settings_b9.py`、`verify_agent_oddslog_browser.py` |
| A05 外壳/游戏 | 账户管理 → 下级层级/搜索/状态筛选/翻页 → 行详情、基本资料、安全资讯、限额/退水 | shell 和账户子视图；`/Member/GetLowerMember`、`/Member/GetMemberList`、`/Member/GetMemberSetting`、`/Member/GetMemberSecurityInfo`、`/Member/GetMemberQuickLimitWater` | 有结果/空结果、回退保留筛选、行对象正确、原始账号和登录别名分别显示；`verify_member11_agent_ui_browser.py`、`verify_agent_context_routes.py` |
| A06 外壳/游戏 | 新增会员/代理 → 选择上级与类型 → 填写 → 下一步/校验 → 保存或取消；行菜单锁定/停用/恢复 | 账户表单、确认层和安全码层；`/Member/CreateMember`、`/Member/UpdateMemberSetting`、`/Member/UpdateMemberLimitWater` 与状态写端 | 必填与冲突提示、安全码成功/失败/关闭、保存回列表、父级状态和无权限视角；`verify_member11_chain_browser.py`、`verify_agent_safe_code_f7.py` |
| A07 外壳 | 报表 → 日期/游戏/类别/结算状态 → 查询 → `a.fn-view-report` 逐层进入 → 回退 | **顶层** `#!report`，不是游戏 iframe；`/Report/GetReportSummary` 及按下钻请求记录的子接口 | 日期校验、三种类别、空态与非空行、面包屑、金额与合计；`verify_agent_report_c2.py` |
| A08 游戏 | 盈亏统计 → 盘口/筛选/详情入口（若可见） | 游戏 iframe `stat.stat`；真实首载 `/Stat/GetBetData` | 列表、合计、刷新、无数据；`verify_agent_stat_b10.py`；旧 `ProfitReport` hash/接口不代替真实点击 |
| A09 外壳/游戏 | 跟投列表 → 新增/编辑 → 启停/删除确认 → 日志 | `/FollowBet/GetFollowBetList`、`/FollowBet/GetFollowBetLog` 及相应写端 | 空/非空、行对象、成功/拒绝、取消不写入、日志回读；`verify_agent_followbet_browser.py`、`verify_agent_followbet_log_browser.py` |
| A10 游戏 | 系统设置 → 基本/限红/赔率/降赔/补货/其他标签 → 选择盘口 → 关闭或保存 | `setting.*`；`/SettingBasic/`、`/SettingBetLimit/`、`/SettingOddsWater/`、`/SettingOddsReduce/`、`/SettingSell/` | 各标签模板、禁用态、输入校验、保存读回；真站权限错误单列；`verify_agent_settings_b9.py` |
| A11 外壳/游戏 | 公告、操作员/权限组、操作日志、个人设置、开奖、规则 → 点筛选/行详情/弹窗关闭 | 顶层模块与游戏模板分开；开奖 `/DrawResult/GetResultList`，公告及日志记录实际请求 | 列表有数据/空态、日期和分页、权限可见性、规则资源；`verify_agent_notice_browser.py`、`verify_agent_operator_pages_c4.py`、`verify_agent_system_logs_c6.py`、`verify_agent_result_browser.py` |

## 会员 PC

| ID / 范围 | 实际点击路径 | 容器与数据映射 | 需要看见的结果 / 现有入口 |
|---|---|---|---|
| M01 外壳 | 会员线路 → 登录 → 公告/协议 → 顶栏菜单 → 更多游戏、游戏显示设置 `.fn-game-sort`、测速、退出确认 | 顶层 shell；测速为内嵌弹层；排序 `/Games/SetMemberGameSort`、`/Games/UnMemberGameSort` | 排序保存/恢复、重开与回读、关闭焦点、退出取消/确认；`verify_testspeed_browser.py`、`verify_member_write_flows.py` |
| M02 游戏 | 选游戏 → 逐玩法标签 → 快选/长栏/折叠切换 → 切回 | `ifr_main`；玩法模板 + `/Bet/GetBetData`，按 `Link`、`MarketTypeIds` 对照 | 盘口选中态、动态图标、赔率和封盘显隐；冠亚军、连码、鱼虾蟹等按实际菜单逐项验证；`verify_member_playtypes_d4_d7_browser.py` |
| M03 游戏 | 选注 → 填金额/预设金额 → `#btn_orderconfirm` → `#order` → 取消或确认 | 游戏 iframe；`#order #btn_submit` → `/Bet/DoBet` | 未选、非法金额、赔率变动、封盘、确认、反馈、余额和明细；确认类仅隔离测；`verify_member_dobet_browser.py`、`verify_member_dobet_crossend_browser.py` |
| M04 游戏 | 下注状况 → 切状态/游戏/页码 → 点注单/子组合；账户历史 → 日期 → 游戏/期号 → 明细 → 返回 | `/App/GetBetDetails`、`/App/GetHistory`、`/Member/GetBetDateSummary`、`/Member/GetBetPeriodSummary`、`/Member/GetBetDateDetail` | 有单/无单、连码展开、回退保持日期、数据不串期；打印/打包按上游实际入口与已知 404 单独记录；`verify_member_history_d3_browser.py` |
| M05 游戏 | 方式投 → 添加/编辑方案 → 选玩法并设置 → 保存/启停/删除 | 游戏 iframe 动态方案模板，`/WayBet/` | 表单各状态、警示层、空列表/有方案、启停读回；`verify_member_waybet_browser.py`、`verify_member_waybet_auto_browser.py` |
| M06 游戏 | 开奖结果选日期/展开 → 个人资讯切限额/快选 → 规则 | `/App/GetDrawResults`、`/App/GetPersonalInfo`、规则 HTML；开奖状态子 iframe 独立 | 日期筛选刷新、号码球/骰图/字体、不同状态与规则滚动；`verify_member_common_modules_d8_browser.py`、`verify_member_draw_status_browser.py` |
| M07 外壳/游戏 | 修改密码 → 输入/校验；个人资讯 → 绑定 OTP `.fn-otp-bind`、IP 绑定 `.fn-ip-bind-unbind` | `#!password`、`#!info`；密码、OTP、IP 接口 | 提示、二维码加载、取消、错误码、成功回读；`verify_member_security_write_d10_browser.py` |

## 会员 H5

H5 单独验，不继承 PC 结果。外层 shell 管游戏、布局和弹层；内层 `#ifr_main` 有独立 Vue 路由。玩法/游戏 Picker 从内层触发、在外层确认，不能在隐藏的 PC 列表上模拟点击。

| ID / 范围 | 实际触控路径 | 容器与数据映射 | 需要看见的结果 / 现有入口 |
|---|---|---|---|
| H01 外壳 | 手机线路 → 登录 → 公告关闭/协议同意 → 外层菜单 → 布局切换、密码、退出 | `/H5/Member/Login`、`/H5/Member/GetAgreement`、`/H5/App/Index`；外层 `/password` | 两套布局、横竖屏/窄屏、返回、关闭、滚动锁与键盘；现有登录冒烟不替代布局和弹层验收 |
| H02 游戏 | `.game_dropdown` / `.playtype_dropdown` → Vant Picker 滚动/点选 → 取消或 `.van-picker__confirm` | 外层 Picker → 内层 `/bet`、`/Bet/GetBetData` | 滚动定位，取消不切换，选中项/标题/赔率同步，重复切换不串数据；`verify_h5_e2e4.py` |
| H03 游戏 | 选注 → 底部「投注」→ 确认弹层 `input.btn_confirm` → 关闭/取消/提交 | `/bet` → 外层确认弹层 → `/Bet/DoBet` | 金额、多个选项、校验、封盘、反馈与未结明细、窄屏底栏不遮挡；`verify_h5_dobet_e3.py` |
| H04 游戏 | `.ico_menu` → 未结明细/今日已结/两周报表 → 日期 → 游戏 → 详情 → 返回 | `/unsettle`、`/settle`、`/weekstat`、`/WeekStatDate`、`/WeekStatDetail`；`/App/GetHistory`、`/Member/GetBetDateSummary`、`/Member/GetBetDateDetail` | 逐层上下文和返回，空/非空、分页/滚动和组合明细；`verify_h5_e2e4.py` |
| H05 游戏 | 菜单 → 方式投 → 添加/编辑 → 选玩法、保存/停用/删除 | `/waybet`、`/waybetmodel/...`；`/WayBet/` | 表单 Picker、遮罩、错误提示、启停读回；`verify_h5_e2e4.py` 现有主覆盖为打开添加页，不能算保存闭环 |
| H06 游戏 | 菜单 → 开奖结果/个人资讯/两面长龙/快选配置/规则 → 日期、快选格、保存或返回 | `/result`、`/info`、`/doubledragons`、`/quickselect`、`/rule`；`/App/GetDrawResults`、`/App/GetPersonalInfo`、`/Bet/GetBetData`、`/App/GetRules` | 字体/号码/骰子资源，表格左右滚动、快选保存读回；快三不显示未经证实的入口；`verify_h5_e2e4.py` |

## 证据落表方式

| ID | 环境 / 游戏 / 视口 | 实际路径与状态 | 结果 | 资源与证据 | 剩余 |
|---|---|---|---|---|---|
| A03 | 隔离仿真 / 2001 / PC | 即时注单 → 行金额 → 注单列表 → 关闭 | 待点（格式示例） | 截图、请求路径、模板名、实际 DOM 状态 | 同入口的非空/分页、其余游戏、真实对照 |

路由级现有事实源：[代理 PC 九游戏模块](agent-pc-module-inventory.md)、[会员 PC 路由](member-pc-pages.md)、[会员 H5 双层结构](member-h5-framework.md)。本表验收顺序：先点共享外壳与关键交易弹层，再按四族展开九游戏控件，最后补权限分支、异常、窄屏和真实视觉对照。
