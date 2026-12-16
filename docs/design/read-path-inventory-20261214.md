# 账户资金读取路径盘点（2026-12-14 实测）

> **2026-12-15 01:09 全量扩量（以此为准）**：`read_source_policies` 新增启用策略 `all-accounts-all-games-20261215`（priority 300，无 account/game scope，所有账号 × 九款游戏读 Go）；旧 `canary-nine-games` 已停用。会员读源不再限 3/6 个 QA 账号、不再限 5 款游戏。以下“金丝雀/3 账号/5 游戏”段落是 2026-12-14 历史盘点。

> 范围：账户/信用/现金/账本/报表在 Go PostgreSQL 与 sim state.json 之间的读取口径。
> 方法：直接读取运行中进程环境变量、systemd 配置、共享库实际策略、sim/Go 源码调用链。
> 结论先行：**写入已大部分 Go-first，读取仅在会员端金丝雀阶段；代理/管理端读取完全没有接 Go。**

## 一、运行环境实测（共享环境，非真实站）

| 端 | 进程 | Go 读取桥接环境变量 | 实际读取来源 |
|---|---|---|---|
| 会员 sim 18084 | `daxin-sim@member` | LEDGER_BASE/QUOTE_BASE/READ_SOURCE/STRICT 全部已配置 | 按库内策略；2026-12-15 起所有账号 × 九款游戏 go |
| 代理 sim 18083 | `daxin-sim@agent` | READ_SOURCE=1、LEDGER_BASE 已配置（不配 STRICT） | 账户树金额读桥 Go；其余 sim |
| 管理 sim 18082 | `daxin-sim@admin` | READ_SOURCE=1、LEDGER_BASE 已配置（不配 STRICT） | 账户树金额读桥 Go；其余 sim |

per-end 环境文件机制：`/opt/ops/daxin-release/<end>.env`，三端文件均存在。

## 二、数据库读源策略实测

`read_source_policies` 当前启用策略：

```
all-accounts-all-games-20261215 → source=go, priority=300
范围：无 account/game scope，即所有账号 × 九款游戏
```

- 旧 `canary-nine-games` 已停用（`enabled=false`，`effective_to=2026-12-15 01:09`），历史 scopes 保留作审计。
- 覆盖账户：全部共享会员（9 个 sim 账号均已在 Go accounts 表）。
- 覆盖游戏：9 / 9。
- 审计表 `read_source_changes` 新增“创建全量策略”“停用旧策略”两条。

含义：**会员资金读取已全量走 Go；sim 仅在 Go 失败/非 go 裁决时按 strict 语义回退或报错。**

## 三、sim 内部仍在独立 mutate 资金的引擎

| 引擎 | 位置 | 触发方式 | 风险 |
|---|---|---|---|
| `settle_due_bets` | shared/sim.py | `api_bet_data`、`api_member_info` 每次读取都先结算 | 非金丝雀账户由 sim 独立结算，与 Go 结算结果可能金额/时间不一致 |
| `_credit_daily_reset` | shared/sim.py | `_state()` 每次读 state 都执行 | 信用重置双引擎；sim 用 `time.strftime` 服务器本地时区，Go 已固定 Asia/Shanghai |
| `place_bet`（waybet 引擎） | shared/sim.py:5597 | 自动投注引擎直接写 sim | 这些注单**永不进入 Go**：Go 报表/账本缺单，sim 余额却扣了 |
| `_followbet_*` 跟注 | shared/sim.py | 跟注匹配走 sim 账户行 | 同上 |

**这是最危险的发散结构**：同一会员，UI 下注走 Go，自动投注走 sim；两套各自结算、各自重置。

## 四、读取路径统一状态清单

### 会员端（18084）

| 接口/功能 | 读取源 | 状态 |
|---|---|---|
| Bet/GetBetData 余额字段 | 全量账户走 Go ledger | 🟢 Go |
| Member/GetInfo Credit/Balance | `_member_wallet_values`：Go ledger 优先，失败回退 sim（STRICT=1 时抛错） | 🟢 Go 全量 |
| 赔率 Quote | QUOTE_BASE 已配置，按 read-source 裁决 | 🟢 Go 全量 |
| 注单历史周汇总 | Go ledger（全量账户） | 🟢 Go 全量 |
| 注单明细 drill-down | sim bets.json，无 Go 桥 | 🔴 已确认缺陷 |
| 未结注单 BetMoney 汇总 | sim bets.json | 🔴 未统一 |
| 方式投注/跟注产生的效果 | 纯 sim | 🔴 结构性发散 |

### 代理端（18083）

| 接口/功能 | 读取源 | 状态 |
|---|---|---|
| 账户列表/账户树 | sim agent_accounts | 🔴 未统一（写已 Go-first，读未接） |
| 即时注单监控（注额/汇总/明细弹窗） | 按账户逐行读源裁决：go 取 Go `/api/internal/monitor/open-bets`，sim 取本地 bets | 🟢 2026-12-16 统一（见第八节） |
| 盈亏统计 | sim `_profit_filtered_bets`（生产 nginx 实际把 ProfitReport 路由到 Go，sim 版仅供 QA） | 🟡 路由分裂 |
| 报表 /Report/* | nginx 路由到 Go | 🟢 Go |
| 会员余额展示（代理视角） | sim | 🔴 未统一 |

### 管理端（18082）

| 接口/功能 | 读取源 | 状态 |
|---|---|---|
| 账户管理 | sim agent_accounts | 🔴 未统一 |
| 监控 | sim | 🔴 未统一 |
| 报表 /Report/* | nginx 路由到 Go | 🟢 Go |
| 报表桥接会话 | **2026-12-14 已收口**：根因是 operator zzkk68888 无密码 hash 且 operator 分支无 demo 后门，管理端无账号能拿桥；已种子 QA operator 密码（secrets 文件），operator 登录→桥签发→nginx 报表 200→admin 树桥接全链路 PASS，证据 `capture-evidence/local-verification/admin-operator-bridge/`；混合冒烟 fallback 去除属测试门禁整改另计 | 🟢 已收口 |

## 五、已确认的具体风险点（按优先级）

1. **R1 双结算引擎（2026-12-14 已短路，f304fe1）**：sim `settle_due_bets` 对 Go 管辖账户注单跳过（含注销退款），判定置于到期检查之后零热路径开销。stray 注单在 sim 不再结算——其正确归宿是迁移时搬入 Go，而非 sim  fiction 结算。sim 账户结算行为不变。
2. **R2 双信用重置（2026-12-14 已短路，f304fe1）**：sim `_credit_daily_reset` 跳过 Go 管辖行（下级配置额度合计仍按配置值算，不受跳过影响；跳过行不产生 sim 重置审计）。补充事实：本机时区即 Asia/Shanghai，时区差为理论风险；真问题是双引擎各重置各的。三端裁决一致性靠 agent.env/admin.env 补齐（见 R4 备注）。
3. **R3 waybet/followbet 结构性 bypass（2026-12-14 已拆引信）**：自动投注引擎直接调 sim place_bet，不走 nginx、不走 Go。已装三道闸门（d966b68）：Go 管辖账户启用拒绝/引擎跳过/跟注复制跳过，共享环境当前零活跃方案，引信已拆；Go 原生实现排路线图（真实站功能不可下线）。
4. **R4 代理/管理端零桥接（2026-12-14 账户树金额已桥，c0d78a6）**：代理端 GetMemberList/GetMemberSetting 的信用额度与余额按逐行 read-source 裁决桥接 Go 账房（先批量后裁决，Go 故障整批 fail-soft）；结构/状态字段不桥（创建/更新/状态/存取款已全量写穿 Go、失败即拒，两边准实时一致）。Monitor 监控接 Go 降级为独立工作流——梳理证实监控无真实站取证、Go 长龙/期号面板不全，需先补取证再开发，不在资金主线。管理端账户树复用同一桥（admin=true 同视野逻辑）。剩余：投注汇总/存取款读取、监控独立线。
5. **R5 读源裁决缓存**：`_go_read_source`/`_go_ledger` 各有 2 秒缓存，策略变更后最长 2 秒不一致窗口（可接受，但压测/对账时需知悉）。
6. **R6 sim 余额回退路径**：`_member_wallet_values` 在 STRICT=0 时 Go 失败静默回退 sim。当前生产 member 配置 STRICT=1（正确），但 QA 隔离环境默认非 strict——QA 通过不等于生产行为。
7. **R7 注单明细未统一（已确认，2026-12-14 已修复并部署 b6cbcb3）**：
   - 会员历史**周汇总** `api_history` 已接 Go（`_go_ledger_days`，空快照视为权威——正确）。
   - 会员下注状况**明细** `api_bet_details` 已接 Go：`/api/internal/member/ledger/open` 跨日期取未结仓，
     read-source 裁决一致的账户以 Go 为权威（含空结果），strict 下失败报错不静默回退；非金丝雀账户保持 sim 原路径。
   - 端到端验证（共享环境 b6cbcb3）：hyqa01 经 nginx→Go 下注 BetId 1277 后，下注状况实时可见；
     周汇总同日行同时计入该注（BetCount/BetMoney 一致）——汇总与明细同源闭合。
   - 证据 `capture-evidence/local-verification/open-bet-bridge-b6cbcb3/`；回归 7/7 + 全量 116/116 + Go 集成 193 项。

## 六、第二阶段实施清单（按依赖排序）

| # | 工作项 | 验收标准 |
|---|---|---|
| 1 | ~~会员注单明细 api_bet_detail 接 Go~~ ✅ 已部署（b6cbcb3，未结仓部分；已结/撤单明细页待办） | hyqa01 端到端实证：下注即见、汇总明细同源 |
| 2 | 补明细钻取冒烟：canary 账户下注→周汇总→明细逐行核对 | 浏览器证据 |
| 3 | waybet/followbet 引擎改造 | 分两步：①闸门隔离 ✅（d966b68，Go 管辖账户启用拒绝/引擎跳过/跟注复制跳过）②Go 原生实现排路线图（上线迁移前必须完成，真实站功能不可下线） |
| 4 | sim settle_due_bets 对 Go 管辖账户短路 | canary 账户 sim 不再独立结算 |
| 5 | sim 信用重置对 Go 管辖账户短路 + 时区统一 | 边界日双引擎结果一致或单引擎 |
| 6 | 代理端读桥：账户树/即时注单/会员余额接 Go | agent.env 落地 + 回归 |
| 7 | 管理端读桥 + 报表桥接会话收口 | 混合冒烟 17/17 |
| 8 | 读源策略推广：**2026-12-15 已全量（所有账号 × 九款游戏）**，旧 canary 停用；此前第一批 QA 链（2026-12-14）：zzk688/dxqa01/dxqa02 进 scopes，端到端铁证 hyqa03 ParentBalance=100000(Go) vs sim 死值 500，证据 `capture-evidence/local-verification/policy-expansion-qa-chain/`；非 QA 行（huiyuan111 等）留全量迁移 | 每批扩量前后对账证据 |
| 9 | QA 隔离环境 STRICT 行为与生产对齐 | QA/生产同一失败语义 |

## 七、边界声明

- 本盘点针对本地共享环境（2026-12-15 运行版 5cc6b21），未访问真实站。
- sim 侧 QA 隔离环境（181xx/182xx/183xx）有意不接 Go，用于对照测试，不属于缺陷。
- `account_credit` 仍为历史快照，不在读取链路中。

## 八、即时注单资金读源统一（2026-12-16，RIZ-1409）

**问题（实测）**：共享发布 `agent.env`/`admin.env` 只有 `DAXIN_GO_READ_SOURCE=1`、`DAXIN_GO_LEDGER_BASE`，**没有** `DAXIN_GO_MONITOR_SOURCE`。原实现把该环境开关当硬闸门，于是同一批未结注单：会员账本、代理账户树金额、代理报表读 Go，代理/管理端即时注单却读 sim `bets.json`——Go 成交的注单在监控页不出现。隔离复现：Go 有 2 笔未结注单、会员未结合计 2.0，代理监控显示本地 bets 3.0（其中一笔 Go 单完全不见），另一分支显示 0。

**修复**：

- Go 新增 `GET /api/internal/member/read-source/batch?accounts=a,b,c&game_id=`，一次返回多账号来源；`Resolve` 与批量共用同一套策略加载/匹配（`loadRules`/`matchRule`），语义与单账号接口一致。
- sim 即时注单改为按账户逐行裁决：`_monitor_fund_rows` 合并 Go 未结注单（go 管辖）与本地 bets（sim 管辖），同一 `BetId` 以 Go 为准；`_current_monitor_rows`（汇总/明细弹窗）与 `_current_bet_rows_for_stat`（盈亏统计）共用该合并。
- `DAXIN_GO_MONITOR_SOURCE` 降级为兜底：仅在策略关闭或批量裁决失败时保持旧整页单一来源口径；批量裁决失败 fail-soft 退回旧口径，会员端严格模式直接报错。

**验收**（隔离 agent/admin sim + dev Go 19100，环境与共享发布一致）：

- `tools/verify_fund_read_paths_1409.py --mode repro`（基线 `07acfb3` 干净导出）复现分叉：代理 A=3.0（只有本地单）、代理 B=0.0，明细弹窗与盈亏统计同为 3.0。
- `--mode verify` **13/13**：代理 A=2.0、代理 B=2.0（各自分支）、管理端=4.0、会员未结=2.0 全部来自 Go；监控汇总、明细弹窗（`Monitor/GetBetList`）、盈亏统计（`Stat/GetBetData`）三个消费面分别断言；把 `devuser01` 钉到 sim 策略后三者一起回退本地 3.0，代理 B 仍 2.0（不串分支）。
- `--mode failsoft` **6/6**：批量裁决端点 404（旧 Go 先于 sim 发布）时，会员账本仍读 Go，监控/明细/统计保持本地 bets 且页面正常，不隐藏数据。
- 证据 `capture-evidence/local-verification/riz1409-fund-read-paths/`；python 全量 118/119（唯一失败 `test_agent_wallet_bridge` 在基线 `07acfb3` 干净导出上同样失败）、Go `go test ./...` 通过、读源集成测试（含批量）通过。

