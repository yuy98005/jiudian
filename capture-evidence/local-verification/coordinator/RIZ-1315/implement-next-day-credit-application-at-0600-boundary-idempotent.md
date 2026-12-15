# RIZ-1315 | 次日信用额度 06:00 生效

**本地候选通过，交全栈3（`tester-2`）独立复验。** 基线 `8157374`，包含配置修复 `eeaa75e`，使用既有 `0019` schema。Linear 只读核对为 `In Progress`、无 `blockedBy`；不等同母单验收。复用 `owner-operations-20261215/E-fix/report.md` 的原生浏览器保存/回读和 `E-boundary/report.md` 的真实扫描入口现状证据。新增 Go/sim 测试均先在无消费者时确认 06:00 失败：仍是 `100 / 87.25`、上级 `900`、待生效 `true/60`。

## 固定时钟结果

Go 走实际 `/api/manage/account/update` 与设置回读，用 `CreditResetter.SetClock` 推进 `Run` 调用的 `ResetDue`；所有 DB 断言使用仅监听私有 Unix socket 的空库夹具。sim 用独立 JSON 文件，通过代理端设置 handler 触发原有惰性读取，仅在探针进程注入北京时间。没有改系统时钟；以下是机制测试，不是自然时钟、浏览器三端或原站实测。

| 北京时间 | 会员有效额度 / 余额 | 信用上级余额 | 现金余额 | 06:00 调整 |
|---|---:|---:|---:|---|
| 前日首次扫描 | 100 / 80 | 880 | 37 | 待生效 `true/60`，只建 00:00 日锚点 |
| 00:00:00 | 100 / 100 | 900 | 37 | 仍是 `true/60`；两笔 `+20` 午夜重置 |
| 05:59:59 | 100 / 87.25 | 900 | 37 | 仍是 `true/60`；已构造午夜后的余额变化 |
| 06:00:00 | 60 / 47.25 | 940 | 37 | 待生效清空；Go `credit_adjust -40`、`credit_assign +40`、一条管理审计，三者共用引用 |
| 06:00:00 同刻及 06:01:00 | 60 / 47.25 | 940 | 37 | 无新增，无重复调整 |

- Go 首次扫描在 06:01 仍正常生效；整个生效日漏跑不补账。管理审计插入故意失败时，会员、上级、待生效和流水全部回滚。日重置与调额分开；现金账户既不重置也不参与次日调额，不动现金上级的钱包。
- Go 复用 `account_credit` 第 1 组配置保存时间和既有账本、管理审计表，无新迁移。昨日本地日历日保存的配置，只在今天 06:00 至午夜间消费；过期配置不回填、不自动清除，想换到新的生效日须重新保存。冲突时按账号写入的锁顺序处理，消费前锁内重查待生效。
- sim 仅对本地管辖数据惰性生效，Go 管辖仍以 Go 为准；sim 给会员和信用上级各存一条带同引用的管理审计，**不把它计为 Go 钱包流水**。没有验证多 sim 进程对同一 JSON 文件的并发写入。

## 复跑与限制

- 私有 PG 空库应用 `0001`–`0019` 作隔离夹具，用 `tools/import_catalog.py --sql-only` 生成九游戏 SQL 并注入该库。仅把 `DAXIN_DATABASE_URL` 指向私有 socket 并启用 `DAXIN_RUN_DB_TESTS=1`；在 `daxin-server` 跑 `/usr/local/go/bin/go test -p 1 -count=1 ./...`，9 个测试包通过。专项可用 `-v ./internal/admin -run '^Test(NextDayCreditApplication|AccountNextDayCreditConfiguration)$'`。`go build ./...` 与 `go vet ./...` 通过。
- sim 用候选工作树内生成的临时开发 RSA，独立执行 `tests/test_next_day_credit_1315.py`、`test_credit_daily_reset.py`、`test_agent_account_settings_write_flow.py`、`test_agent_account_write_through.py`、`test_money_modes_1315.py`、`test_agent_account_lifecycle.py`，共 29 项通过。初次广跑缺游戏字典／开发 RSA，仅为隔离夹具失败；补齐后相关门禁通过。未运行包含固定共享 19000 依赖的 Python 全量门禁。
- 未访问真实站、共享服务或共享数据，未下注真钱，未发布、推送或写 Linear。母单剩余的同版本原生三端对账和未证实的现金规则不在本次通过范围。

DX_BASE: 8157374
DX_RESULT: LOCAL_DELIVERY_READY_FOR_INDEPENDENT_REVIEW
