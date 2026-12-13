# RIZ-1368 owner-fix-1（DRAW-01 回补架构缺陷修复）

工单：RIZ-1368
结论：DELIVERED。本轮只处理上游复验（owner-review-1）指出的明确缺陷并补回归，未改动其他逻辑。

## 上游指认的缺陷

`status<>1` 但带非空号码的脏行（未开状态的半成品/手工写入）：扫描正确判定为缺口入队，但 `GormResultStore.FindResult` 不检查 `status`，`Service.Result` 把任何非空号码当缓存命中——处理过程不请求官方、不补正行就写 `done`，且重扫因 `ON CONFLICT DO NOTHING` 不会复活任务，形成永久缺期。

## 修复（读写两侧已定判断统一）

`daxin-server/internal/draw/repository.go`：`FindResult` 只把 `status=1 AND draw_result<>''` 的行视为已定结果——这正是 `SaveResult` 不可覆盖红线（`WHERE draw_result='' OR status<>1` 才允许补写）的补集。接口注释固定该不变量。修复后脏行读取视同缺失 → 官方取号 → 红线允许补写 → 行补正为 status=1 官方号码，任务才真正 done。已定行（status=1 且号码非空）不可覆盖门槛不变。无其他消费方依赖读取未定行（`FindResult` 仅经 `Service.Result` 使用）。

## 回归与验证

1. **缺陷捕获证明**（负面对照）：临时还原读侧条件后私有库演练，新增两项回归精确失败、其余 13 项全过——`owner-fix-1.defect-proof.log`（exit 1；`TestBackfillRehearsalNonFinalRowWithCodesCorrected` 复现 task=done 且未请求官方、`TestGormResultStoreIgnoresNonFinalRowWithCodes` 复现脏行被当结果）。随后立即恢复修复代码。
2. **修复后双轮演练**：`tools/verify_draw_backfill_1368.sh`（run_loopback 网络命名空间 + 私有 PostgreSQL Unix socket + httptest 官方夹具）两轮均 **15/15 通过、0 失败、通过集相同**（较首轮 11 项新增 2 项回归 + 2 项既有存储契约测试纳入演练口径）：
   - `TestBackfillRehearsalNonFinalRowWithCodesCorrected`：脏行入队后真实请求官方（requests>0），行补正为 status=1、source=official_history、官方号码，任务 done；
   - `TestGormResultStoreIgnoresNonFinalRowWithCodes`：存储层契约——非空号码的 status=0 行读取为 nil，官方结果可补正落库；
   - 首轮 11 项（停机窗口、零散缺期、重复零重取、官方缺期过期、占位行、重启续试、状态机单测）全部保持通过。
   证据：`owner-fix-1.backfill-test-run1.log`、`owner-fix-1.backfill-test-run2.log` 及对应 result JSON（run1 sha256 `b4127ddb0c35a909…`、run2 `0824230b350a8b26…`，差异仅为测试耗时噪声）。
3. `go test ./...` 8/8 包通过；`go test -race ./internal/draw` 通过；`go vet` 与 gofmt 干净。
4. 工具修正：`verify_draw_backfill_1368.sh` 证据文件名增加轮次前缀参数（第二位置参数），避免后续轮覆盖首轮基线证据；以 `owner-fix-1-check` 前缀复跑验证 15/15。基线首轮证据文件已按 HEAD 原样恢复，未受污染。

## 限制

- 复验报告其余结论（两轮指纹、覆盖范围、真实数据未核实）不变；本轮未访问真实站、共享库、凭据或 Linear。
- 脏行如何产生（手工/半成品写入路径）不在本单范围；修复保证此类行不再阻断回补。
- 演练仍为期数压缩合成窗口，真实 42h 全量回补与上游限流策略未验。

DX_RESULT: DELIVERED
DX_BASE: df6eef1e8aa226ae63086ab43e01eccb991dd826
DX_PARENT: c06ccc8c68c119f5faeb1f300da2d007c5ff6e46a213a88a458b777ee9f01a10
DX_EVIDENCE: capture-evidence/local-verification/coordinator/RIZ-1368/owner-fix-1.backfill-test-run1.log 与 run2（各 15/15 pass，通过集相同）；owner-fix-1.backfill-result-run1.json 与 run2.json（exit 0）；owner-fix-1.defect-proof.log（负面对照：还原创缺陷后仅 2 项新回归失败）；daxin-server/internal/draw/repository.go、backfill_integration_test.go、repository_integration_test.go；go test ./... 8/8、-race 通过
