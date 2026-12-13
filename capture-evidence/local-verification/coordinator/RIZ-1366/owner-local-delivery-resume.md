# RIZ-1366 owner-local-delivery-resume（DATA-01）

工单：RIZ-1366
结论：DELIVERED。本轮在指定基线 `dc5905294c6744dc00b2ce0da75161d70469311a` 上补做尚未完成的本地核对：直接使用该基线原生 `tools/audit_credit_snapshot.sql` 与 `daxin-server/internal/bet/ledger_http.go`，不再借助外部提交副本；用内存 SQLite 对 audit 判定口径做合成逐户交叉核对，并输出计数矩阵。结论仍是：被对照路径中当前 `credit/balance/credit_reset_day` 的读写归属为 `accounts` 当前行；`account_credit` 是 0012 迁移时点组快照，开户、迁移导入、日重置和账本读取均不把它写成当前值，不得用历史组快照覆盖当前账户值。

## 范围、基线与既有证据边界

- 工作树/基线：`dc5905294c6744dc00b2ce0da75161d70469311a`；工作树起始干净。
- 本轮新增核对对象：原生 `tools/audit_credit_snapshot.sql`、原生 `ledger_http.go`/`model.go`，并复核 0012、开户、迁移导入、日重置源码。
- 既有脱敏背景仅作数据：主仓 `capture-evidence/local-verification/delivery-baseline-20261213-etoxfwiu/account-read-audit-20261213.md` 第 28–30、52–56 行。上一轮写路径内存模型不重复执行；本轮补的是 audit SQL 判定口径、计数矩阵和原生账本文件。
- 不访问真实站、共享 PostgreSQL、共享服务、凭据、生产、资金操作或 Linear；不执行 DDL/DML。SQLite 数据库只存在于内存，全部账户为 `Sxx_*` 合成标签。

## 字段、数据来源和更新责任矩阵

| 字段 | 当前数据来源 | 0012 建表迁移 | 开户脚本 | 迁移导入 | 日重置 | 账本读取 | 本轮判定 |
|---|---|---|---|---|---|---|---|
| `accounts.credit` | `accounts` 当前行 | 一次性复制到 `account_credit.amount` | 新 QA 户插入 | 首次插入显式 `Credit`，缺失才回退 `Amount`；同 ID 重跑更新 credit | 只读，用作跨日重置目标 | 只读并返回当前值 | 账户级当前值 |
| `accounts.balance` | `accounts` 当前行 | 一次性复制到 `account_credit.balance` | 新 QA 户插入 | 首次插入源 `Balance`；同 ID 重跑不覆盖当前 balance | 信用模式跨日写为 credit；非零差额写 `balance_logs` | 只读并返回当前值 | 账户级当前值 |
| `accounts.credit_reset_day` | `accounts` 当前行 | 一次性复制到 `account_credit.credit_reset_day` | 不写 | 不写 | NULL 首次只建锚点；跨日推进日期 | 不返回、不回写 | 账户级重置状态 |
| `account_credit.amount/balance/credit_reset_day` | 组级迁移时点快照/后续组级口径 | 对当时已有账户写组 1 快照 | 不写 | 不写；`migration_opening` 流水不是组快照 | 不写，故快照值可落后当前账户 | 不读取 | 不得当作当前余额来源 |
| `balance_logs.amount/balance_after` | 账户级资金流水 | 不写 | 不写 | `migration_opening` 仅缺失时写一次 | `credit_daily_reset` 仅非零差额时写 | 不用它重算响应余额 | 只在严格前提下解释差异 |

原生源码静态核对 17/17 pass：audit 只读、CASE 顺序、时间边界、`IS DISTINCT FROM`、聚合输出；0012 一次性复制；开户不写组快照/重置日；迁移显式零额度、重跑不覆盖余额、期初流水非组快照；日重置写 accounts 不写组快照；账本读 accounts 当前行且不读写组快照。逐项结果见 `owner-local-delivery-resume.sql-run1.json` 的 `static_checks`。

## audit SQL 口径核对

原始 PostgreSQL 预检的关键边界已静态固定：

1. CASE 优先级为 `missing_group_1 → multiple_groups → modified_snapshot → ambiguous_timestamp → unexplained → explained_by_logs → matched`。
2. `b.created_at = c.created_at` 只判定同时间戳歧义；流水重放只统计严格 `b.created_at > c.created_at`。
3. 外层 `>=` 由“等于判歧义 + 严格晚到参与重放”的并集覆盖。
4. 重置日使用 `IS DISTINCT FROM`，因此账户侧 NULL 与快照日期不同也算差异。
5. 原脚本最终只输出层级、资金类型、结果和计数，不输出账户身份或原始金额。

内存 SQLite 交叉核对采用公开映射：`bool_or` → `count(*)<>0`，`FILTER WHERE >` → 同不等式标量 `sum`，`IS DISTINCT FROM` → 受控文本日期的 `IS NOT`。该映射只验证判定逻辑，不声称替代 PostgreSQL 行为验证。

## 合成逐户与计数矩阵

输入：14 个全合成账户、13 条组快照、6 条合成流水。新增边界样本为 `S13_BEFORE_LOG_UNEXPLAINED`（快照前流水不得参与解释）和 `S14_NULL_RESET_DISTINCT`（账户侧 NULL 与快照日期不同仍为重置日差）。独立 Python 分类器与 SQLite 行级结果 14/14 完全一致；SQLite 聚合矩阵与逐户行重新聚合完全一致。

全局结果计数：`matched=4`、`explained_by_logs=2`、`missing_group_1=2`、`unexplained=3`、`ambiguous_timestamp=1`、`multiple_groups=1`、`modified_snapshot=1`。

| 层级 | 资金类型 | 结果 | 户数 | 零额度 | 额度差 | 余额差 | 重置日差 |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 | 1 | matched | 1 | 0 | 0 | 0 | 0 |
| 2 | 1 | explained_by_logs | 1 | 0 | 0 | 1 | 1 |
| 3 | 1 | matched | 1 | 0 | 0 | 0 | 1 |
| 11 | 1 | ambiguous_timestamp | 1 | 0 | 0 | 1 | 0 |
| 11 | 1 | explained_by_logs | 1 | 0 | 0 | 1 | 1 |
| 11 | 1 | matched | 2 | 1 | 0 | 0 | 1 |
| 11 | 1 | missing_group_1 | 2 | 0 | 0 | 0 | 0 |
| 11 | 1 | modified_snapshot | 1 | 0 | 0 | 0 | 0 |
| 11 | 1 | multiple_groups | 1 | 0 | 1 | 1 | 0 |
| 11 | 1 | unexplained | 3 | 0 | 0 | 3 | 0 |

逐户要点：`S03/S04` 缺组行且 migration 期初流水不能替代组快照；`S05` 显式零额度仍为有效 matched；`S06/S14` 证明重置日差可独立于余额差存在，包括 NULL/date 差异；`S07/S08/S13` 三户均 unexplained，正负差额不能跨户抵消，快照前流水也不能解释；`S09` 同时间戳判歧义；`S10/S11` 多组或快照已改均不可按单组未改快照重放；`S02/S12` 只在快照后流水精确重放时判 explained_by_logs。完整行级数据在 JSON `accounts` 字段。

## 实际验证

1. `python3 -m unittest tests.test_riz1366_snapshot_sql -v`：6/6 通过，日志 `owner-local-delivery-resume.unittest.log`。
2. `python3 tools/verify_riz1366_snapshot_sql.py` 连续两次退出 0；`overall.status=pass`，静态检查 17/17 pass、0 fail。
3. Python/SQLite 行级交叉核对 `mismatches=[]`；`aggregate_matches_rows=true`。
4. 行级数据加计数矩阵的内部重复 SHA256：`796c81c76fb3d480d185fd328418b8820f2427ccc4525e366a47a2910e4c8755`。
5. 两次完整 JSON 证据 `owner-local-delivery-resume.sql-run1.json` 与 `owner-local-delivery-resume.sql-run2.json` SHA256 均为 `5bbda736ee1f3e383e4fe45a07d239ba4b001725035a0a00948c3ca4454fd760`，`cmp` 一致。
6. 输入源码与验证工具 SHA256 已写入 JSON `inputs`；未包含真实账户、密码、令牌或共享库输出。

## 对 DATA-01 的解释边界

- 缺组行可以是开户/迁移导入路径不建 `account_credit` 的结果；是否存在真实户仍需 DATA-02 独立逐户核对。
- 重置日差可由日重置只写 `accounts.credit_reset_day` 解释；它不是金额错误证据，也不能反向证明余额正确。
- 只有单组、快照未改、无同时间戳歧义且严格晚于快照的流水精确重放时，余额差才可解释为历史快照；其他差额保持 unexplained/not replayable。
- 任何合成或流水吻合都不构成用旧快照回填 `accounts` 当前余额的授权。

## 未覆盖项/限制

- 未连接 PostgreSQL；SQLite 交叉核对不验证 PostgreSQL 执行计划、类型精度、索引、时区、并发锁或触发器。
- 未启动服务、浏览器、共享 sim 或 Go；未做接口级端到端、真实迁移演练或真实数据库重放。
- 未核对真实账户身份、别名、现金户、全量迁移和期初完整性；DATA-02/RIZ-1314 与 1315 仍需独立验收。
- 本轮不重复上一轮写路径内存模型；其结论仅作为既有交付背景，不作为本轮新增执行证据。
- 行级 `member_key` 是合成标签；原 audit 脚本本身仍只输出聚合计数。

DX_RESULT: DELIVERED
DX_BASE: dc5905294c6744dc00b2ce0da75161d70469311a
DX_PARENT: none
DX_EVIDENCE: capture-evidence/local-verification/coordinator/RIZ-1366/owner-local-delivery-resume.sql-run1.json 与 run2（pass，sha256 均为 5bbda736ee1f3e383e4fe45a07d239ba4b001725035a0a00948c3ca4454fd760；行级+矩阵重复 sha256 796c81c76fb3d480d185fd328418b8820f2427ccc4525e366a47a2910e4c8755）；capture-evidence/local-verification/coordinator/RIZ-1366/owner-local-delivery-resume.unittest.log（6/6 OK）；tools/verify_riz1366_snapshot_sql.py；tests/test_riz1366_snapshot_sql.py
