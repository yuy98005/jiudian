# 大信后端架构蓝图（Go 版 · 2026-12-09 定稿）

> 定位：sim 蓝本 → Go 真实后端的迁移图纸，可直接照着开发。
> 用户决策：① 开奖接官方（开发期本地生成，官方接口后补）② 后端栈 **Go**（用户确认可维护）。
> 选型权衡记录：FastAPI（蓝本翻译最省但 GIL 扛不住高并发注单）→ Elixir（博彩业天花板 bet365 在用，但小团队维护不现实）→ **Go（性能/部署/维护的最优平衡）**。

## 一、技术栈（Go 版定稿）

| 层 | 选型 | 用途 |
|---|---|---|
| 语言/框架 | **Go 1.22+ / Gin** | HTTP 路由、中间件（session/鉴权/参数绑定） |
| ORM | **GORM** | PostgreSQL 访问、事务（资金必须 ACID） |
| 数据库 | **PostgreSQL 14+**（本机 14.25 已验证） | 注单/余额/结算/报表主库 |
| 实时/缓存 | **Redis + go-redis** | 期号状态、赔率热点、session、推送通道 |
| 实时推送 | **WebSocket（nhooyr.io/websocket 或 gorilla）** | 赔率变动/期号倒计时/开奖推送三端 |
| 任务调度 | **Asynq（Redis 队列）+ 期号 goroutine** | 期号生命周期、结算任务、报表物化 |
| 部署 | **单二进制 + systemd + nginx + Docker** | 极简运维 |

## 二、项目结构（建议）

```
daxin-server/
├── cmd/server/main.go        # 入口：装配依赖、起 HTTP+调度
├── internal/
│   ├── auth/                 # cookieless session（/(S(xxx))/ 形态保持，前端零改）
│   ├── bet/                  # 下注/注单/历史（DoBet 核心写）
│   ├── game/                 # 期号/赔率/开奖（DrawSource 挂这里）
│   │   ├── draw_source.go    # 开奖源接口
│   │   ├── local_draw.go     # 开发期：确定性随机（移植 sim 算法）
│   │   ├── official_draw.go  # 后补：官方开奖接口
│   │   └── period.go         # 期号状态机 goroutine
│   ├── member/               # 会员账户/快选/追号
│   ├── agent/                # 代理层级/开户/盈亏
│   ├── admin/                # 管理端（报表/设置/权限/开收盘）
│   ├── report/               # 报表（60 字段公式已验证）
│   ├── settlement/           # 结算（派彩/退水/占成/赔率差，单事务）
│   └── ws/                   # WebSocket hub（按游戏/期号分房间）
├── api/openapi.yaml          # 由接口契约生成（契约先行）
├── migrations/               # SQL 迁移
└── go.mod
```

## 三、开奖数据源抽象（Go interface，硬要求）

```go
// game/draw_source.go —— 每期开奖号码唯一来源，全端同源
type DrawSource interface {
    GetNumbers(gameID int, periodNo int64) ([]int, error)
}

// 三种实现，配置切换 DRAW_SOURCE=local|official|manual
// - LocalDraw：开发期，确定性随机（seed=期号哈希，移植 sim draw_numbers 算法，行为与现网一致）
// - OfficialDraw：后补，拉官方开奖落库；GetNumbers 优先读库，无则拉取
// - ManualDraw：运营控盘，管理端手开写入

var Draw = NewDrawSource(os.Getenv("DRAW_SOURCE")) // 工厂，仅此处依赖配置
```

**铁律**：
- 开奖号码某期一旦确定（落 `draws` 表），管理/代理/会员（PC+H5）**全部读同一来源**，不得各自生成（现 sim 共享已满足，Go 版保持）
- `/DrawResult/GetResultList` 等接口**响应结构不随来源改变**（前端零感知）
- 官方接口到位后仅改 `DRAW_SOURCE=official` 一个环境变量

## 四、期号状态机（goroutine 实现 actor 模型）

借鉴 Elixir actor 思路，用 Go 原生能力实现：

```go
// game/period.go
type PeriodActor struct {
    gameID   int
    periodNo int64
    state    PeriodState // Open→Closing(封盘前27s)→Closed→Drawn→Settled
    ch       chan PeriodCmd // 命令通道（封盘/开奖/结算/人工开收盘 override）
}

// 每个进行中的期 = 一个 goroutine，命令经 channel 串行处理（无锁安全）
func (a *PeriodActor) Run() {
    for cmd := range a.ch {
        switch cmd.Type {
        case CmdClose:   a.close()      // 封盘：拒注（DoBet 返回已封盘）
        case CmdDraw:    a.draw()       // Draw.GetNumbers 取号落库，WS 推送开奖
        case CmdSettle:  a.settle()     // 派彩/退水/占成，单事务
        case CmdForceOpen/CmdForceClose: a.manualOverride(cmd) // 管理端快速开收盘
        }
    }
}
```

- **封盘提前 27 秒**（真实配置）；营业时间语义按 F3 已验证逻辑
- Asynq 定时投递 Close/Draw/Settle 命令；状态写 Redis 供全端实时读 + WS 推送
- 管理端"快速开盘/关盘"= 向对应 Actor 投递 override 命令，优先级高于调度

## 五、资金与结算（事务红线）

```go
// settlement 核心——单事务，任何一步失败整体回滚
err := db.Transaction(func(tx *gorm.DB) error {
    // 1. 逐注单：派彩（按赔率快照）、退水（按盘口退水率矩阵）
    // 2. 逐级代理：占成（ParentHoldMoney=BetMoney×ParentHoldMoneyRate）
    //              赔率差（ParentOddsDiffMoney，真实公式见证据）
    //              总盈亏（ParentTotalProfitMoney=ParentProfitMoney+ParentOddsDiffMoney）
    // 3. 余额更新（信用/现金双轨，可为负）+ 流水（balance_logs 必写）
    // 4. 报表物化（reports_summary 60 字段）
    return nil
})
```

- **公式唯一依据**：`capture-evidence/admin-full-20261209/report-summary-sample.json`（实测验证，不得凭空推断）
- 退水率按 盘口(HandicapId 1-9=A-I)×玩法 矩阵（system-settings.json 真实值）
- 下注扣款同样单事务：校验期号未封盘→校验余额→扣款→写注单（含赔率/占成/退水快照）

## 六、WebSocket 实时推送（三端）

- Hub 按 `gameID` 分房间；会员/代理/管理端各自订阅关注的游戏
- 推送事件：`period_tick`（倒计时）、`odds_changed`（赔率变动）、`period_drawn`（开奖）、`balance_changed`（余额）
- 降级：老前端轮询接口（GetPageRefresh 等）保留，WS 作为增强，前端可灰度接入

## 七、PostgreSQL 核心表

- `members`：id, parent_id(九级树递归), level(1-11), account, nickname, money_type(信用/现金), status, created_at
- `bets`：id, member_id, game_id, period_no, bet_no, market_type_id, odds_snapshot, money, hold_rate_snapshot, water_rate_snapshot, status, created_at
- `settlements`：bet_id, award, water, parent_hold, odds_diff, profit, settled_at
- `balances` / `balance_logs`：信用/现金双轨余额与流水（可为负，变动必留痕）
- `draws`：game_id, period_no, numbers, source(local/official/manual), drawn_at（唯一约束 game+period）
- `periods`：game_id, period_no, state, open_at, close_at, drawn_at, settled_at
- `reports_summary`：60 字段按真实公式物化（见证据契约）
- `settings`：封盘 27s、退水率矩阵、投注限制(单注最低2元)、报表天数 45/30、锁定 15 天等真实配置
- `operators` / `operator_groups`、`waybets`、`followbets`

## 八、迁移路径（sim → Go，建议六步）

1. **契约先行**：api-contract.md 字段级文档 → 转 `api/openapi.yaml` → Gin 路由骨架（可用 oapi-codegen 生成）
2. **蓝本翻译**：sim.py 业务函数逐模块翻译为 Go service（资金按已验证公式；玩法/赔率结构照 shared/game-blueprints）
3. **数据层**：json 文件 → PostgreSQL（migrations）；bets/state 一次性迁移脚本
4. **开奖源**：LocalDraw 移植 sim 确定性随机（行为与现网一致）；OfficialDraw 留接口后补
5. **三端切换**：前端零改，mock server 地址替换为 Go 服务地址，逐端灰度
6. **压测**：并发下注（极速游戏 30s 一期集中写入）、结算事务、报表性能——json 文件时代的瓶颈必须消除

## 九、数据迁移方案（用户带大信现成业务搬家 · 上线前提）

> 前提：用户现有大信代理树/会员/信用余额要整体迁到自建平台。**大信侧严格只读，不做任何修改。**

### 导出（大信只读，管理端有头浏览器+拦截器）
- **代理层级树**：九级 parent 关系、各级账号/昵称/Level/状态（账户管理模块逐层只读抓）
- **会员账户**：账号、昵称、所属代理、MoneyType(信用/现金)、状态、信用额度
- **期初余额**：各账户当前信用/现金余额（作为新平台 opening balance，含负余额挂账）
- **占成/退水配置**：ParentHoldMoneyRate、盘口退水率矩阵（系统设置已取证）
- **输出**：脱敏 JSON/CSV 迁移包（凭据类不导出，新平台重置密码）

### 导入（新平台）
- schema 映射：`members`（parent_id 树、level、money_type、status）+ `balances`（期初余额+首笔"迁移期初"流水）+ `settings`（占成/退水）
- 余额导入必须配 `balance_logs` 一条 `type=migration_opening` 流水，保证日后对账可追
- 层级树按 parent 自顶向下建，校验层级计数与大信一致

### 切换（低峰执行）
- 选营业时间外（04-08 点）导出快照→导入新平台→校验→开放
- 上线当天团队账号/层级/余额/占成与大信完全一致，无缝接管
- 切换后大信侧只读封存，不再写入

## 十、当前待用户后补的外部依赖
- [ ] 官方开奖接口 → OfficialDrawSource（接口已留好）
- [x] ~~支付通道~~ → **已取消**：用户定案纯信誉记账，平台不接支付，资金线下结算，只保留 balance/balance_logs 记账
- [ ] 部署目标（服务器/域名/SSL）→ 单二进制 + Docker，随时可部署
