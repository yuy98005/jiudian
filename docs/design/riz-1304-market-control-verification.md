# RIZ-1304 玩法停押独立复核

## 已通过：隔离组件

- Sim `test_monitor_linkage` 7/7：覆盖默认关闭、代理角色/名单要求、Go 未确认时 sim 不更新；隔离模式下检查 2001 的玩法停押、恢复、会员侧状态及 2002 不受影响。共享写穿分支用 mock 验证，不代表跨服务联动。
- Go + 独立 PostgreSQL 2/2，无跳过：`TestMarketControlRejectsBetsWithoutChangingOdds` 覆盖未授权及无效批次不改停押状态、2001 目标玩法的拒单和恢复、2002 可成交、原有赔率/单项覆盖保留；`TestMonitorMarketControlReadbackIntegration` 覆盖同玩法两侧的停押回读和跨游戏隔离。监控用例直接写数据库样本，不覆盖浏览器到 Go 的写入链。
- 证据：`capture-evidence/local-verification/riz-1304-independent-x9jGgGXm/` 下的 `run.txt`、`sim.log`、`go.jsonl`。没有访问真实站，也没有改共享配置、路由或数据库。

## 复跑前提

独立 PostgreSQL 通过本地 Unix socket 提供服务，只加载仓库迁移 `0001` 至 `0014` 和游戏目录，不导入共享或真实账号数据。先用 `python3 tools/import_catalog.py --sql-only <临时SQL路径>` 生成 SQL，再用显式指定隔离 socket 和库名的 `psql` 导入。不要直接运行没有 `--sql-only` 的目录导入命令，它指向共享库。

仅迁移建表时，Go 监控用例会得到空 `OddsData`：监控查询依赖 `bet_item_setting_map` 与 `odds_matrix` 的数据。补齐游戏目录后才通过。运行 Go 用例时需要 `DAXIN_RUN_DB_TESTS=1`，并将 `DAXIN_DATABASE_URL` 显式指向隔离库；检查实际的测试通过记录，避免把 PostgreSQL 不可达时的跳过当成通过。

## 仍是切流阻塞项

当前 Go 按 `(game_id, market_type_id)` 存状态，不包含代理线。隔离测试证明不会串游戏，但不能证明不会影响别的代理线。既有真实只读资料中的 `IsReadOnly` 只能说明页面状态，不能证明一级代理有全局写权限。

下一步先确认操作的作用范围，再在隔离环境用两条不同代理线的测试会员取证：同游戏、同玩法、同一期；对照代理监控、会员显示、Go 成交/拒单和余额、注单、流水；再复核恢复及 2002 对照。另需覆盖无授权操作不写入以及跨服务超时后的回读。未补齐前不建议启用共享写穿，本轮不作跨端验收结论。

## 共享同步开关修复复测：`86dba40`

- 当前日状态夹具：共享模式和三种隔离标志来源分别覆盖停押、恢复、同步总开关关闭、玩法开关关闭、Go 拒绝或确认，32/32。共享拒绝时停押状态与状态文件均不变；隔离模式仍可本地更新且不调用 Go。另跑监控、按游戏开收盘及隔离回归，21/21。Go 确认和账号会话是 mock，没有发出服务请求。
- **跨日例外**：用前一日状态夹具，关闭同步总开关后请求返回 `Status=2`，没有调用 Go，也没有改变玩法状态，但触发了现有的首次访问日重置，模拟信用余额从 25 回到额度 50，现金余额不变。`api_update_market_status` 在开关检查前为验证玩法调用 `_monitor_game_odds`，该函数读 `_state()` 时会执行日重置。这不是停押单边生效，但不满足“拒绝无副作用”的严格口径。应让玩法校验使用不触发日重置的目录读取，并补跨日拒绝回归；保留正常业务访问时的日重置语义。
- 证据：`capture-evidence/local-verification/riz-1304-switches-kcuGDjQn/` 的 `result.json`、`regression.log`、`day-boundary.json`。没有访问真实站或改共享状态，本地验证不覆盖真实代理线作用域。

### 跨日副作用还有一条来源

12 个隔离场景分别交叉验证当前日/跨日、正常目录/无副作用的目录夹具，以及同步总开关关闭、名单内一级代理停用、有效一级代理未获 Go 确认。两条账号路径沿用真实 sim 查找，只有 Go 回包模拟。三种拒绝均保留原玩法停押状态、现金余额和空注单文件。

替换目录后，跨日下关闭总开关的拒绝不再动文件，但「账号停用」和「Go 未确认」仍会把合成信用余额从 25 重置为 50。原因是 `_agent_account_find` 和会话校验经过 `_agent_account_rows()`，该函数同样读取 `_state()`，还可能补种账号。修复不能只抽离玩法目录：停押权限判断也要读取不触发重置或补种的账号快照。回归应验证三种跨日拒绝后状态文件不变，并保留正常业务的日重置。

证据：`capture-evidence/local-verification/riz-1304-reject-0KmPjRyN/result.json`。12 个场景验证的是观察结果，不代表「拒绝无副作用」通过。未访问真实或共享服务。
