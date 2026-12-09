# 大信三端仿真 · 问题工单清单（可复制并行执行）

> 生成依据：`docs/daxin-map/` 实账（gap-register / agent-function-matrix / member-pc-pages / h5-inventory）。
> 全局底数：三端总路由 549，真正闭合仅 5；视觉缺失 544、浏览器业务未验收 469、真实 API 证据缺失 304；写操作页面 200（本地闭环 58、待闭环 141）。
> 用途：每个工单自包含，可单独复制给执行者（人或 AI agent）并行跑。工单之间默认独立，标注了依赖的需先完成依赖项。

---

## 通用纪律（所有工单必须遵守，不在各工单内重复）

1. **项目根**：`/opt/workspaces/other-project`（非 git 仓库，**不要**套用 /opt/cdnfly 的 git 提交流程）。
2. **端口**：管理 18082、代理 18083、会员 18084。进程用 `/proc/<pid>/cwd` 区分：`daxin-frontend`=管理、`daxin-agent`=代理、`daxin-member`=会员。
3. **改完 `shared/sim.py` 必须重启对应端口 server 进程**才生效；三端共用 sim，改动影响面要想清楚。
4. **凭据**只放 `/opt/ops/secrets/daxin.env`，不要把账号密码写进代码/文档/工单。真实站账号见 `.devin/skills/daxin-accounts/SKILL.md`（处理登录/抓取/账号权限先读该 skill）。真实账号：代理=一级代理(Level2)、会员 `huiyuan1111`、管理 `cat66666`（管理端默认只读）。
5. **真实站取证风控**：低频、单会话、不连扫敏感模块、抓完登出、失败不自动重试。真实站写操作只在被授权的测试账号上做，且操作后必须恢复原状。
6. **口径纪律**：回归测试通过 ≠ 业务验收完成；局部烟测不能冒充整体验收；每个结论必须有真实证据，推断必须明确标注"推断"。本地闭环(`local_verified`)不能冒充真实站写成功(`real_and_local_verified`)。
7. **临时输出**放 `/opt/ops/tmp/` 或带语义文件名，**不要**写 `/tmp/a`、`/tmp/b` 等单字符文件（触发主机安全误报）。
8. **证据产出**：浏览器/接口证据存 `capture-evidence/<工单语义目录>/`；验证器存 `tools/verify_*.py`；单元测试存 `tests/test_*.py`。
9. **收尾**：完成后更新 `docs/daxin-map/` 对应账本与 `PROJECT-NOTES.md`，并跑全量回归（`for t in tests/test_*.py; do python3 "$t"; done`），当前基线 42/42。
10. **回复用中文**。

---

## A 组 · 共享数据底座（优先级最高，代理+会员两端同时受益）

> 三端共用 `shared/sim.py` + `shared/game-blueprints/`。底座错则两端一起错，优先做。

### 工单 A1：type3 快乐彩正码/单码赔率行真实取证回写
- 端/模块：共享底座 · type3（2202/2203 快乐彩）
- 优先级：P0
- 现状：代理游戏切换验收已确认 type3 `GetBetData` 蓝图（78 行）缺正码(4201)与各球单码赔率行；`shared/game-blueprints/game2203_GetPageInit.json` 里有 4201 正码 20 行（共 26 行），但 `GetBetData` 蓝图未覆盖，导致正码页只有 6 行（应为 20 号码+两面）。
- 目标：2202/2203 正码、各球单码赔率行与真实站一致；正码页渲染行数正确。
- 步骤：①按风控真实站低频只读抓取 2202/2203 `GetBetData`（含正码 4201、各球单码 MarketType）；②回写 `shared/game-blueprints/game2202_GetBetData.json`/`game2203_GetBetData.json`；③核对 sim 分发逻辑；④重启 18083/18084；⑤浏览器验证正码页行数与 marketType 归属。
- 涉及：`shared/game-blueprints/`、`shared/sim.py`、`tools/verify_agent_game_switch_business.py`（参考）
- 证据：真实抓取 JSON + 本地配对截图 + 行数断言
- 依赖：无

#### A1 完成状态（2026-12-08）
- 状态：已完成；详见 `tickets/A1-type3-快乐彩正码-单码赔率行真实取证回写.md` 与 `PROJECT-NOTES.md`。证据：`capture-evidence/type3-getbetdata-a1/manifest.json`、`capture-evidence/local-verification/type3-betdata-browser/result.json`。

### 工单 A2：type3 GetPageInit 首标签语义核对
- 端/模块：共享底座 · type3
- 优先级：P1
- 现状：`SumMoney`/`TotalStatData` 已按真实蓝图修过（type3 len 11），但 `GetPageInit` 首标签（默认选中玩法）语义未与真实站逐项核对。
- 目标：type3 各游戏 `GetPageInit` 首标签、玩法分组、SumMoney 顺序与真实站一致。
- 步骤：真实只读取证 2202/2203 `GetPageInit` → 比对本地 → 修蓝图/sim → 重启 → 断言首标签与分组数。
- 依赖：建议 A1 后做

### 工单 A3：9 游戏 GetBetData 蓝图完整性审计
- 端/模块：共享底座 · 全部 9 游戏
- 优先级：P0
- 现状：仅 2001 数据较完整，其余游戏蓝图来自零散取证，未系统审计赔率行数、marketType 覆盖是否齐全（A1 是已暴露的个案）。
- 目标：产出 9 游戏 `GetBetData` 赔率行数/marketType 清单对照表（真实 vs 本地），标出每个游戏的缺口；能当场修的就修。
- 步骤：逐游戏真实只读取证 `GetBetData` → 与本地蓝图逐行比对 marketType/赔率字段 → 生成缺口表 → 修复 → 重启 → 每游戏断言行数。
- 涉及：`shared/game-blueprints/game*_GetBetData.json`、`shared/sim.py`
- 证据：9 游戏对照表 + 修复 diff + 行数断言
- 依赖：无（与 A1 可合并同类项）

### 工单 A4：9 游戏期号/周期/封盘参数与真实站对齐
- 端/模块：共享底座 · 期号引擎
- 优先级：P1
- 现状：已澄清"同周期游戏期号相同是真实行为"，但各游戏周期长度、封盘提前量、每天期数是否逐项对齐真实站，未系统核。
- 目标：9 游戏的期号格式、周期秒数、封盘规则与真实站一致，产出对照表。
- 步骤：真实只读抓各游戏 `GetLatestDrawResult`/期号信息 → 比对 sim `GAME_CONFIGS` → 修 → 验证期号滚动与封盘窗口。
- 依赖：无

### 工单 A5：赔率波动/自动降赔逻辑审计
- 端/模块：共享底座 · 赔率引擎
- 优先级：P2
- 现状：sim 有赔率波动，但是否复刻真实"自动降赔/营业时间(4-8点)限制"未验。
- 目标：明确本地赔率波动是否需复刻真实降赔规则；如需，实现并测试。
- 步骤：查真实 JS/证据里的降赔规则 → 比对 sim → 决定复刻范围 → 实现+测试。
- 依赖：A3

#### A5 完成状态（2026-12-08）
- 状态：已完成；详见 `tickets/A5-赔率波动-自动降赔逻辑审计.md`、`docs/daxin-map/a5-odds-auto-reduce-audit.md` 与 `PROJECT-NOTES.md`。
- 结论：真实证据不支持种子随机波动；子分公司自动跳水成功样本全部 `IsEnabled=0`，总公司降赔接口无成功配置样本；`非营业时间(4-8)` 是账号授权配置相关约束/提示（服务端是否强制未取证），不是赔率计算输入。本地已取消 ±1.5% 伪随机波动，保留人工调赔，不实现推测型自动降赔算法。

---

## B 组 · 代理端游戏内模块（2001 已闭合，复制其方法论到其余 8 游戏 + 设置/盈亏/调赔）

> 方法论标杆：`tools/verify_agent_monitor_playtypes.py`（即时注单纵向切片）、`tools/verify_agent_game_switch_business.py`（游戏切换）。每个游戏都要：真实取证→契约比对→修复→真实点击浏览器验收→证据留存。

### 工单 B1~B8：代理各游戏即时注单纵向切片（8 个独立工单，每游戏一个）
- B1=2002、B2=2003（赛车类，monitor/1to5/6to10/liangm/betlist/detail）
- B3=2102、B4=2103（时时彩，monitor/zongh/betlist/detail）
- B5=2202、B6=2203（快乐彩，monitor/first~eighth/other/liangm/betlist/detail）
- B7=2300、B8=2301（快三，monitor/betlist/detail）
- 端/模块：代理端 · 对应游戏即时注单
- 优先级：P1（2202/2203 依赖 A1 先做）
- 现状：仅 2001 闭合；matrix 显示其余游戏 browser_business_passed 仅 1-3 项，大量 runtime_passed 未业务验收。
- 目标（每个游戏）：①各玩法标签 DOM 行数正确、每行 marketType 严格匹配该游戏 `G.marketTypeId` 分组、无跨玩法串行；②种子注单联动上屏正确；③详情弹窗按 betNo 过滤；④刷新链路、期号一致性通过；⑤一级代理 persona 的权限边界（看不到实时滚单/快速调赔）正确。
- 步骤：复制 `verify_agent_monitor_playtypes.py` 改造为该游戏版本 → 用该游戏自己的 `betnoMapping`/`marketTypeId` 做断言 → 真实点击玩法标签验收 → 抓 bug 修复 → 存证据。
- 涉及：`daxin-agent/webroot/game-assets/type*/Scripts/app.js`（marketType 分组）、`shared/sim.py`、`shared/monitor_base.json`
- 证据：`capture-evidence/local-verification/agent-monitor-<gameId>/`
- 依赖：赛车/时时彩无；快乐彩依赖 A1

### 工单 B9：代理端 9 游戏 setting.* 真实成功 schema 取证
- 端/模块：代理端 · 系统设置（basic/betlimit/odds/oddsdrop/oddsreduce/oddsreduce2/other/sell）
- 优先级：P1
- 现状：gap-register 显示这些页面大量是 `real_auth_noise_only`/`real_business_error_only`（只抓到登录失效/锁定噪音或业务错误），没有真实成功 schema。
- 目标：对当前一级代理 persona 有权限的设置页，抓到真实成功响应并回写本地 mock；无权限的明确标注权限边界。
- 步骤：真实站低频逐页只读取证 → 区分"真实成功"vs"权限拒绝"vs"业务错误" → 成功 schema 回写 `daxin-agent/mock/data/` → 重启 → 本地渲染验证。
- 风控：设置页敏感，严格单会话低频，失败不重试。
- 依赖：无

### 工单 B10：代理端 stat 盈亏统计取证与本地对齐
- 端/模块：代理端 · stat.stat / stat.detail（盈亏/货量统计）
- 优先级：P1
- 状态：2026-12-08 已完成本地闭环；真实非空字段口径仍为推断，待 F2 协同收口。
- 现状：`/Stat/GetBetData`、`/Stat/SellDetailInitial` 有 schema 但业务数值未与注单对账。
- 目标：盈亏统计页面渲染正确，且数值能与共享 `bets.json` 注单对平。
- 步骤：真实只读取证 → 比对本地 → 种入已知注单 → 验证统计数值与注单一致。
- 依赖：与 F2（数值对账）协同

### 工单 B11：代理端 oddslog 调赔记录
- 端/模块：代理端 · oddslog.oddslog / dialog_oddslog
- 优先级：P2
- 现状：`/SystemLog/GetOddsChangeMarquee` 已确认真实 404/934 并复刻；oddslog 主页面（api None）业务未验。
- 目标：调赔记录页正确渲染空/有数据状态，调赔动作能正确写入并回读。
- 步骤：真实只读取证页面结构 → 本地复刻 → 触发一次调赔 → 验证记录上屏。
- 依赖：B9

### 工单 B12：代理端 result 开奖结果逐游戏对齐
- 端/模块：代理端 · result（9 游戏）
- 优先级：P1
- 现状：`/DrawResult/GetResultList` 有 schema，但逐游戏开奖号码/期号与共享开奖引擎的一致性未逐游戏验。
- 目标：9 游戏开奖结果页与共享 `game*_GetLatestDrawResult.json` 一致。
- 步骤：逐游戏比对开奖引擎输出与页面渲染 → 修 → 断言。
- 依赖：A4

### 工单 B13：代理端跨游戏切换扩展验收（全 9 游戏）
- 端/模块：代理端 · shell 游戏切换
- 优先级：P1
- 现状：`verify_agent_game_switch_business.py` 只覆盖 type1→2→3→1，未覆盖 type4(快三)与全部 9 游戏两两切换。
- 目标：9 游戏（含 2300/2301）非默认玩法切入、互切、切回均不白屏、hash 只保留模块级、数据/期号/玩法标签正确。
- 步骤：扩展现有验证器覆盖 type4 与更多切换腿 → 跑 → 修 bug → 证据。
- 依赖：B1~B8 至少同类型游戏先闭合
- 状态：2026-12-08 已完成本地业务验收；36/36 组两两切出+切回通过，证据 `capture-evidence/local-verification/agent-game-switch-business/result.json`，详见 `PROJECT-NOTES.md`。

---

## C 组 · 代理端 shell 模块（60 项，多数 runtime_passed 未业务验收）

### 工单 C1：盈亏统计 profit_report 8 子页业务验收
- 端/模块：代理 shell · profit_report.{list/detail/ledger/contribution/member_summary/profit_report/myhold/larger}
- 优先级：P1
- 现状：多为 schema_no_real_success + runtime_passed。
- 目标：各子页真实 schema 取证 + 本地渲染 + 数值与注单对平。
- 步骤：真实只读取证 → 回写 → 种注单 → 对账 → 断言。
- 依赖：F2

### 工单 C2：报表 report（明细/退水/退水明细）
- 端/模块：代理 shell · report.detail / report.discount / report.discount_detail
- 优先级：P1
- 现状：浏览器 passed 但真实 schema 缺失。
- 目标：真实取证 + 本地渲染 + 退水数值正确。
- 依赖：F2

### 工单 C3：跟投 followbet 视觉与业务闭环
- 端/模块：代理 shell · followbet.{add/edit/list/log}
- 优先级：P1
- 现状：本地写流程已闭环(local_write_flow_verified)，但视觉未配对、真实站未验证。
- 目标：真实/本地视觉配对 + 跟投业务与注单联动正确。
- 步骤：真实只读截图 → 本地配对 diff → 跟投创建→注单联动验证。
- 依赖：无

### 工单 C4：管理员/管理员组 operator / operator_group 权限系统
- 端/模块：代理 shell · operator.{add/edit/operator/log}、operator_group.{add/edit/operator_group}
- 优先级：P1
- 现状：真实 schema 部分 real_success，但权限边界、增删改业务未验。
- 目标：子管理员增删改、权限组分配、越权拦截正确。
- 步骤：真实只读取证 → 本地实现 → 权限边界测试。
- 依赖：无

### 工单 C5：公告 notice 业务闭环
- 端/模块：代理 shell · notice.notice
- 优先级：P2
- 现状：permission_boundary_verified，业务展示未验。
- 目标：公告列表/发布/会员端可见性联动。
- 依赖：无

### 工单 C6：系统日志/登录日志/管理日志
- 端/模块：代理 shell · log.log / log.memberlogin / log.membermanage / operator.log
- 优先级：P2
- 现状：runtime_passed。
- 目标：各类操作正确写日志并可查询回读。
- 依赖：C1~C5 操作产生日志后做

### 工单 C7：个人中心/修改密码/安全码
- 端/模块：代理 shell · info / password / SetUserSafePassword / securityInfo
- 优先级：P1
- 现状：info 有 real_success，password/securityInfo 业务未验。
- 目标：个人资讯展示、改密码、安全码设置/校验流程正确。
- 依赖：与 F7（安全码两段式）协同

### 工单 C8：代理开会员 Level11 完整业务链
- 端/模块：代理 shell · account（开会员）
- 优先级：P0
- 现状：已做"一级代理开下级代理 Level3 + 退水 + OTP + 自定义账号"，但"代理开会员 Level11 → 会员初始资料/退水/限额 → 会员首次登录自定义账号 → 正确层级下注 → 上级可见"未做。
- 目标：完整跑通代理开会员到会员下注、上级代理可见的全链。
- 步骤：真实站授权测试账号上开会员(可逆) → 记录契约 → 本地复刻 → 全链浏览器验收。
- 依赖：F4 状态语义协同；与会员端下注联动

---

## D 组 · 会员 PC（206 页面项，仅 3 项闭合）

> 方法论复用代理端纵向切片。会员 PC 与代理端同源(G.map+jQuery)，工具可改造复用。投注页共用 `/Bet/GetBetData`，必须靠 `Link`+`MarketTypeIds` 区分玩法。

### 工单 D1：会员 2001 投注玩法纵向切片（标杆）
- 端/模块：会员 PC · 2001（liangm/guany/1to10/1to5/6to10）
- 优先级：P0
- 现状：默认 liangm 渲染 54 items 无 JS 错误（已探查），但逐玩法行数/marketType/赔率未系统验；仅 liangm/guany/waybet 闭合。
- 目标：5 个投注玩法逐一真实点击验收——行数正确、marketType 归属正确、赔率与共享蓝图一致、无跨玩法串行；快捷/一般、号码/大小/单双/亚冠龙虎筛选、快选正确。
- 步骤：写 `tools/verify_member_2001_playtypes.py`（参考代理 monitor 验证器）→ 真实点击玩法导航 → 抓 `/Bet/GetBetData` 的 link/marketTypeIds 参数 + 渲染行数 → 比对 → 修 bug → 证据。
- 涉及：`daxin-member/webroot/game-assets/type1/`、`shared/game-blueprints/game2001_GetBetData.json`、`shared/sim.py`
- 证据：`capture-evidence/local-verification/member-2001-playtypes/`
- 依赖：无（会员端标杆，优先做）

### 工单 D2：会员 2001 DoBet 下注链路真实验收
- 端/模块：会员 PC · 2001 下注
- 优先级：P0
- 现状：`verify_member_dobet_browser.py` 已覆盖本地下注流程，但真实站下注契约（请求参数、成功/失败响应、余额变动）未取证；裸 HTTP `api_bet_data` 返回 GENERIC_OK 空结构的问题需正视。
- 目标：真实站授权会员账号下注契约取证（可逆小额）→ 本地复刻 → 下注→余额→注单→代理即时注单可见全链。
- 步骤：真实低频小额下注取证 → 记录 DoBet 请求/响应/余额 → 本地对齐 → 全链验证。
- 依赖：D1；与 F1 联动协同

### 工单 D3：会员 2001 history 账户历史/报表
- 端/模块：会员 PC · 2001 history.{history/date/period/detail/betprint}
- 优先级：P1
- 现状：`/App/GetHistory`、`/Member/GetBetDateSummary/PeriodSummary/DateDetail` 有接口，业务数值未对账。注意 `history.betprint` 模板真实站 404。
- 目标：历史/日期/期号汇总与明细正确，与注单对平；betprint 按真实 404 处理。
- 依赖：D2

### 工单 D4：会员 2002/2003 投注玩法切片
- 端/模块：会员 PC · 2002/2003（赛车类同 2001 结构）
- 优先级：P1
- 目标：复用 D1 验证器到 2002/2003，逐玩法验收。
- 依赖：D1

### 工单 D5：会员 2102/2103 投注玩法切片（时时彩）
- 端/模块：会员 PC · 2102/2103（整合/两面盘/第一~五球/总和/过关/色波）
- 优先级：P1
- 现状：时时彩玩法结构与赛车不同（zhengh/zongh/guoguan/sebo），未验。
- 目标：各玩法行数/marketType/赔率正确。
- 依赖：D1 + A3

### 工单 D6：会员 2202/2203 投注玩法切片（快乐彩）
- 端/模块：会员 PC · 2202/2203（两面盘/第一~八球/正码/连码）
- 优先级：P1
- 目标：正码/连码等特色玩法正确，依赖底座正码数据。
- 依赖：D1 + A1

### 工单 D7：会员 2300/2301 投注玩法切片（快三）
- 端/模块：会员 PC · 2300/2301（整合/鱼虾蟹 zhengh/yuxx）
- 优先级：P1
- 目标：快三特色玩法正确。
- 依赖：D1 + A3

### 工单 D8：会员 PC 通用模块 result/info/rule
- 端/模块：会员 PC · result(开奖)/info(个人资讯)/rule(规则) 9 游戏
- 优先级：P1
- 现状：`/App/GetDrawResults`、`/App/GetPersonalInfo`、`/App/GetRules` 有接口，跨游戏分发已修过部分，未逐游戏验。
- 目标：9 游戏开奖/个人资讯/规则正确。
- 依赖：A4

### 工单 D9：会员 PC waybet 方式投完整链路
- 端/模块：会员 PC · waybet.{waybet/add/double/dragon/draw/position/track}
- 优先级：P1
- 现状：waybet 是已闭合 3 项之一，但只覆盖部分；追号/跟投各 detail 接口业务未全验。
- 目标：方式投创建/编辑/暂停/删除/各类型 detail 完整闭环。
- 依赖：D2

### 工单 D10：会员 PC 写操作安全项（改密/绑定IP/OTP/游戏排序）
- 端/模块：会员 PC · ChangePassword/AddMemberBindingIps/DeleteMemberBindingIp/BindGaOtpCode/SetMemberGameSort
- 优先级：P2
- 现状：行为账本记录了接口，本地写流程部分已验，真实站未主动测试。
- 目标：本地写流程闭环 + 权限/失败分支正确；真实站按需低频取证。
- 依赖：无

---

## E 组 · 会员 H5（双层 Vue，与 PC 不同技术栈，单独验）

### 工单 E1：H5 真实登录初始化（替换 mock DoLogin）
- 端/模块：会员 H5 · 登录/初始化
- 优先级：P0
- 现状：`/H5/Member/DoLogin` 仍接受任意 `Info=x` mock 成功，未接真实登录、初始化、安全状态机。
- 目标：真实站 H5 登录→协议→`/H5/App/Index` 初始化契约取证 → 本地复刻真实初始化流程（含会话、MemberInfo、游戏列表）。
- 步骤：真实低频取证 H5 登录初始化全链响应 → 本地实现 → 验证初始化数据正确。
- 依赖：无（H5 一切业务的前提）

### 工单 E2：H5 内层 14 路由逐条业务验收
- 端/模块：会员 H5 · 内层路由（bet/rule/info/waybet/quickselect/weekstat/unsettle/settle/result/doubledragons 等，快三 12 条）
- 优先级：P1
- 现状：壳+iframe 跑通，深层路由业务未验。
- 目标：每条路由渲染正确、数据正确、路由间切换不串数据。
- 依赖：E1

### 工单 E3：H5 下注链路 DoBet
- 端/模块：会员 H5 · `/Bet/DoBet`
- 优先级：P1
- 现状：H5 下注接口已识别，未实现真实链路。
- 目标：H5 下注→余额→注单→PC/代理可见全链。
- 依赖：E1 + D2（共享下注语义）

### 工单 E4：H5 各游戏玩法导航与赔率
- 端/模块：会员 H5 · playtype 切换（赛车5/时时彩7/快乐彩11/快三2）
- 优先级：P1
- 现状：playtype 点击只切玩法拉赔率，未验赔率正确性。
- 目标：各游戏 H5 玩法赔率与共享蓝图一致。
- 依赖：E1 + A3

### 工单 E5：H5 手机视觉配对
- 端/模块：会员 H5 · 全部路由
- 优先级：P2
- 现状：仅 1 张 `game2301.png` 运行截图，无真实/本地逐页视觉基线。
- 目标：同设备尺寸真实/本地逐路由截图配对 + diff。
- 依赖：E2

---

## F 组 · 横向/联动（贯穿两端）

### 工单 F1：三端业务联动（下注→即时注单→结算→报表）
- 端/模块：会员下注 → 代理即时注单/风控 → 开奖结算 → 余额报表
- 优先级：P0
- 现状：各段局部验过，端到端未串。
- 目标：会员下一注 → 代理即时注单出现 → 期号开奖结算 → 会员/代理余额与报表同步变动，全链数值一致。
- 步骤：种入/真实下注 → 逐环节断言 → 修断点 → 出联动验证器。
- 依赖：D2 + B 组对应游戏 + F2

### 工单 F2：数值/资金计算正确性对账
- 端/模块：共享底座 · 占成/退水/赔率差/货量折扣/派彩/余额/信用
- 优先级：P0
- 现状：所有验收都在证"接口通、页面像"，没有一项证"算得对"。
- 目标：下注金额→占成→退水→派彩→余额变动这条计算链数值精确，报表能与注单一笔笔对平。
- 步骤：构造已知参数的注单 → 手工推导期望数值 → 断言 sim 计算结果 → 修计算 bug。
- 依赖：无（越早做越好，是 F1/C1/C2/B10 的基础）

### 工单 F3：期号状态机（开盘/封盘/开奖/结算 + 营业时间）
- 端/模块：共享底座 · 期号生命周期
- 优先级：P0
- 现状：只有"期号在滚动"，封盘拦截、开奖结算触发、营业时间(4-8点)限制未验。
- 目标：封盘前后下注行为正确、到期自动开奖结算、跨期三端一致、营业时间规则复刻。
- 依赖：A4

### 工单 F4：账号状态语义业务效果（锁定/停用/停押）
- 端/模块：代理+会员 · 状态写操作的实际效果
- 优先级：P0
- 现状：锁定/停用/停押接口已真实+本地双验证，但"状态到底影响什么"未验——锁定/停用是否阻断登录、停押是否只阻断下注、是否影响全部下级。
- 目标：明确并复刻三种状态对登录、下注、下级的真实影响。
- 步骤：真实站授权测试账号上验证状态效果(可逆) → 本地复刻 → 测试。
- 依赖：无

### 工单 F5：信用/现金 MoneyType 双模型
- 端/模块：共享底座 · 资金模型
- 优先级：P1
- 现状：当前测试代理 MoneyType=1(信用)，现金模式(MoneyType=2)的"改信用额度 vs 存/取金额"是两套流程，现金 persona 完全没覆盖。
- 目标：区分并分别验证信用/现金两种资金模型；现金模式需专门测试账号。
- 依赖：F2

### 工单 F6：剩余额度回收/存取款权限边界
- 端/模块：代理 · 额度操作
- 优先级：P1
- 现状：`DoSaveDraw`、`RecycleBalance` 等资金写操作未系统取证；`Level==0` 剩余额度回收当前一级代理 persona 未必有权限。
- 目标：明确各资金操作的权限边界与真实契约，有权限的可逆验证。
- 依赖：F5

### 工单 F7：安全码两段式 Status=7 统一复现
- 端/模块：共享 · 写操作安全码状态机
- 优先级：P1
- 现状：真实站首次写操作常见 `Status=7`(要安全码)→输入后 `Status=1`，本地各写接口未统一复现该状态机。
- 目标：本地统一实现安全码两段式交互，与真实一致。
- 依赖：无

---

## G 组 · 视觉基线批量配对（544 项缺失，按批拆）

> 方法标杆：代理 P0 已做（`tools/capture_real_agent_visual_p0.py` / `capture_local_agent_visual_pair.py` / `tools/visual_diff.py`，PIL 逐像素，环境无 numpy）。注意真实截图文件名覆盖冲突问题（`pc-nav-_.png` 被 14 导航名复写）需先修命名。

### 工单 G1：代理端视觉基线批量配对（按游戏分批）
- 端/模块：代理端 · 9 游戏 + shell
- 优先级：P1
- 现状：341/343 仍 visual_missing，仅 monitor/账户列表 P0 已配对。
- 目标：逐游戏真实/本地同路由同 viewport 截图 + diff，产出差异清单并整改结构性差异（动态噪声除外）。
- 依赖：对应游戏 B 组业务先闭合（否则配对的是错内容）

### 工单 G2：会员 PC 视觉基线批量配对
- 端/模块：会员 PC · 9 游戏
- 优先级：P1
- 现状：203/206 visual_missing。
- 目标：同 G1，会员 PC 各玩法页配对。
- 依赖：对应 D 组业务先闭合

### 工单 G3：会员 H5 视觉基线批量配对
- 端/模块：会员 H5 · 全路由
- 优先级：P2
- 目标：手机尺寸逐路由配对。
- 依赖：E5

### 工单 G4：视觉工具链增强
- 端/模块：工具 · visual_diff.py
- 优先级：P2
- 现状：真实截图命名覆盖冲突；动态噪声(期号/倒计时/注额)未遮罩导致 diff 偏高。
- 目标：修复截图命名唯一性；支持动态区域遮罩/区域化 diff，让 diff 聚焦结构差异。
- 依赖：无（建议先于 G1~G3 做，提升配对质量）

---

## H 组 · 管理端（只读，不碰写操作）

### 工单 H1：管理端只读取证与样式核对
- 端/模块：管理端 daxin-frontend(18082)
- 优先级：P2
- 现状：管理端基本未动，连系统只读取证都没做完。
- 目标：管理端各页面只读取证（不碰任何业务写操作）+ 真实/本地样式核对。
- 风控：管理端 `cat66666` 默认只读，严禁写操作。
- 依赖：无（可独立并行）

---

## 建议执行顺序（给排程参考，非强制）

1. **最先做（解锁最多、是别人的地基）**：A1、A3（底座数据）、F2（数值对账）、D1（会员标杆）、E1（H5 登录）、C8（开会员全链）。
2. **第二梯队**：A2/A4、B1~B8、D2~D9、F1/F3/F4。
3. **第三梯队**：B9~B13、C1~C7、D10、E2~E4、F5~F7。
4. **最后**：G 组视觉（依赖业务先闭合）、H1 管理端。

> 并行建议：A 组底座与 F2 数值是多数工单的前置，优先并行打通；D 组会员 PC 与 B 组代理游戏可并行；E 组 H5 独立可并行；G 组视觉务必等业务闭合后再做，避免给错内容做基线。
