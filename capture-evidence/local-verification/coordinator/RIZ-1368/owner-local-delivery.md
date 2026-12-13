# RIZ-1368 owner-local-delivery（DRAW-01 开奖追溯回补架构）

工单：RIZ-1368
结论：DELIVERED。已在候选基线 `dc59052` 上实现追溯回补架构并用隔离环境合成演练验收：启动/运行期按游戏扫描缺口、仅回补官方已开奖期、重试状态持久化跨年重启续试、重复执行幂等、占位行补全且已定行不可覆盖。全部证据来自私有 PostgreSQL（仅 Unix socket）与 httptest 官方夹具，未访问共享库、真实第三方或任何外部网络（全程在 run_loopback 网络命名空间内执行）。

## 架构（本单交付内容）

1. **迁移 `daxin-server/migrations/0016_draw_backfill.sql`**：新增 `draw_backfill_tasks`（game_id+period_no 主键；state pending/done/expired；attempts、first_failure_at、next_retry_at、last_error、finished_at）；`ALTER TABLE ... OWNER TO daxin`；登记 `schema_migrations` 台账。开奖号码仍唯一写入 `draws`，任务表只记录补取进度。
2. **`internal/draw/backfill.go`**：
   - `ExpectedDrawnPeriods` 按蓝本公式枚举各游戏应有期号（定宽期号字典序即时间序，跨日界正确）；
   - `Scan` 按游戏对照扫描窗口（默认 72h，覆盖 42h 停机实证窗口）内应有期号与 `draws` 已定行（status=1 且号码非空），缺口含整行缺失与占位行两类，登记任务 `ON CONFLICT DO NOTHING`——重扫不重置已有状态；单游戏扫描失败只记日志不波及其他游戏；
   - `ProcessDue` 单 goroutine 轮次处理，每轮每游戏最多 1 个任务（防单游戏积压饿死其他游戏）；取号只经 `Service.Result`（store 优先、幂等落库）；成功后 done；限频/未到开奖时刻顺延不计失败；其余失败 attempts++ 并指数退避，首次失败满 horizon（默认 24h）标记 expired 停止重试；读库连续失败指数退避避免刷屏；
   - `BackfillConfig.Games` 限定扫描范围（nil 全部九款），供灰度与隔离测试。
3. **`cmd/server/main.go` 接线**：回补与实时摄入**共用同一个 official 实例**（共享限频窗口，不翻倍上游请求压力），但回补 Service 只接 official——绝不接 local/auto 回退源，停机缺口不可能被填入虚构号码；`local` 蓝本模式（开发/隔离演练）不启动回补，`DAXIN_DRAW_BACKFILL_SCAN_HOURS=0` 可整体关闭。回补在独立 goroutine 运行，与 scheduler/settlement 无锁共享。

## 验收逐条对照

| 验收条件 | 证据 |
|---|---|
| 启动/恢复按游戏扫描缺口，仅回补官方已开奖且本地缺失的期 | `TestBackfillRehearsalOutageAndScatteredRecovery`：11 期连续停机窗口 + 2 期零散缺期全部入队并补齐；已定实时行绝不成任务。`TestBackfillRehearsalOfficialMissingExpiresWithoutFabrication`：官方缺期重试至 expired，从不写库，邻期正常补齐（单期不阻塞其他期） |
| 回补行与实时行数据上不可区分 | 同一写入路径 `Service.Result→SaveResult`；逐行断言 status=1、号码格式与上游一致、draw_time 等于蓝本开奖时刻（与实时行完全同构）；source 取值 `official`/`official_history` 均为实时补取路径自身会写出的值（RIZ-1312 实证）；消费方 `FindResult` 读取无差别 |
| 重复执行不产生重复或覆盖 | 恢复后重复扫描 0 新任务、重复处理 0 取号（对夹具官方请求数零增长，store 优先去重）；对已回补行注入不同号码的 SaveResult 被红线拒绝，行保持首次结果（唯一约束 + `WHERE draw_result='' OR status<>1`） |
| 失败重试状态持久化，重启后续试至成功或超期 | `TestBackfillRehearsalRestartContinuesPersistedRetry`：全新 Backfiller/Service 实例（模拟进程重启）后重扫不重置状态，attempts 1→2、first_failure 原样延续；`TestBackfillFailureRetriesPersistentlyThenExpires`：超期后 expired 且永不虚构落库 |
| 不阻塞后续期正常摄入 | 独立 goroutine；每游戏每轮限 1 任务；`TestBackfillRoundRobinPreventsSingleGameStarvation` 与 `TestBackfillSingleFailureDoesNotBlockOtherPeriods` |
| 重复回补/官方缺期/占位行三场景 | 见上；`TestBackfillRehearsalPlaceholderFilledFinalRowUntouched`：占位行（status=0 空号码）被扫描识别并补全为官方号码；已定行即便与上游不一致也不入队、不改写 |

## 实际验证

1. `tools/verify_draw_backfill_1368.sh`（在 `python3 tools/run_loopback.py` 内执行）：私有 PostgreSQL 集群仅监听 Unix socket，应用全部 16 个迁移（含台账与 `daxin` 属主断言），httptest 夹具模拟官方最新/历史接口。连续两轮均 **11/11 通过、0 失败、通过集相同**（4 项隔离库集成演练 + 6 项持久化状态机单测 + 既有历史补取回归）。
2. 证据文件：`owner-local-delivery.backfill-test.log`（run2）、`owner-local-delivery.backfill-test-run1.log`（run1）及对应 result JSON；关键日志行：停机窗口 11 期 + 零散 2 期补齐且重复执行零重取、官方缺期重试后过期无虚构、占位行补全且已定行不受上游分歧影响、重启保留 attempts 与 first_failure。
3. `go test ./...`（全部 8 个有测试的包）通过；`go test -race ./internal/draw` 通过；`go build ./...` 通过。

## 限制与未覆盖项

- 未连接真实第三方开奖站、未部署共享环境；迁移 0016 尚未应用到共享库（属发布流程，不属本单）。真实站出号节奏、history 保留深度与限流策略未验。
- 演练停机窗口按期数压缩（11 连续期），机制与期数线性无关；42h 全量窗口未逐期重放。
- 回补与实时摄入共享官方限频窗口：重灾回补期间实时取号可能偶发 rate-limited 顺延（不计失败、秒级重试），非架构性阻塞；生产 pacing 参数（轮次 2s/每游戏 1 期）可按上游容忍度调。
- horizon 以首次真实取号失败起算；进程在首次取号前反复崩溃时不启动计时（与既有 scheduler 语义一致）。
- 告警外发（draw_backfill_expired/done 日志的采集投递）仍属 RIZ-1323 范围；已结期纠错属 RIZ-1312 建议流程，本单不提供更正能力。
- auto 模式下实时路径本身仍可能写入 local 回退行；回补不纠正此类既定行（scan 视其为已定）。生产强制 official 后该路径不生效。

DX_RESULT: DELIVERED
DX_BASE: dc5905294c6744dc00b2ce0da75161d70469311a
DX_PARENT: none
DX_EVIDENCE: capture-evidence/local-verification/coordinator/RIZ-1368/owner-local-delivery.backfill-test.log（run2，11/11 pass）与 owner-local-delivery.backfill-test-run1.log（run1，11/11 pass，通过集相同）；owner-local-delivery.backfill-result.json 与 result-run1.json（go test exit 0）；daxin-server/internal/draw/backfill.go、backfill_test.go、backfill_integration_test.go；daxin-server/migrations/0016_draw_backfill.sql；tools/verify_draw_backfill_1368.sh；go test ./... 8/8 包通过、go test -race ./internal/draw 通过
