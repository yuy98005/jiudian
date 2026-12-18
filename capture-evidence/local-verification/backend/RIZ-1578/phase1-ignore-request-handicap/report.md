# RIZ-1578 第一段：会员不能再自己换盘

基线：`git fetch origin integration-work` 之后 `HEAD` 与 `origin/integration-work` 都是 `d83025b6e53819482b15467b6d3d23db63bd6508`。从这个头开出分支 `local/backend/RIZ-1578/phase1-ignore-request-handicap`。产品提交 `ebbe1783f942123a2bb6195d272e324d6d83d3fe`，父提交就是这个基线。评估文件只读，没有并进分支：`/root/orca/workspaces/other-project/riz-1578-handicap-scope/capture-evidence/local-verification/backend/RIZ-1578/handicap-scope.md`。没有 push，没有合并，没有开 PR，没有部署，没有重启共享服务，没有改 nginx，没有访问真实站，没有写 Linear，没有改 `/opt/workspaces/other-project`。

## 当前盘规则

sim 账户行没有单独的盘口字段，这一段也不新造字段、不改表。当前盘是现有授权集合 `_member_handicap_ids` 排序后的第一个。没有配置时这个集合仍是 `[1]`。授权交集为空时仍返回 `当前账号无可用盘口`。请求里的盘号，包括另一个合法盘、未授权盘和非法值，都不能改当前盘，也不再写入 `member_handicap_selected`。`GetBetData` 下发的 `HandicapIds` / `HandicapNames` 只留这一盘，不能再当成可切换集合。`place_bet` 和 `api_do_bet` 按这个当前盘计价、记退水、写注单盘号。

Go 的当前盘是 `accounts.handicap_id`。缺省、没有账户行、未登录，或盘号不在 1 到 9，都按 1。`Place` 不再用注单项里的 `HandicapID` 覆盖它。HTTP `Quote` / `Quotes` 不再读查询里的 `handicap_id` / `handicapId` / `HandicapId`，只按账户当前盘报价。请求盘和当前盘不一致时，赔率、退水和注单盘号都是当前盘。服务层 `Quote(ctx, game, bet, handicap)` 和 `Quotes(ctx, game, handicap)` 仍按传入的盘号计价，给已经直接传入盘号的调用方用；请求边界在 HTTP。

## 改了哪些文件

产品提交相对基线只动这 9 个文件：

| 文件 | 改动 |
|---|---|
| `shared/sim.py` | `api_bet_data`、`place_bet`、`api_do_bet` 忽略请求盘，按授权集合第一个成交 |
| `daxin-server/internal/bet/service.go` | `Place` 只用 `accounts.handicap_id` |
| `daxin-server/internal/bet/http.go` | `Quote` / `Quotes` 忽略查询盘号 |
| `daxin-server/internal/bet/handicap_request_integration_test.go` | 新的失败用例，证明请求盘不能覆盖账户盘 |
| `tests/test_dobet_write_flow.py` | 原「切到 B 盘仍成功」改为请求另一个盘号后仍是当前盘 |
| `daxin-member/webroot/_pages/games/game2002_index.html` | 去掉 `select#handicapId` |
| `daxin-member/webroot/g/Scripts/Bet/bet.js` | `doChangeHandicap` 不再换盘；刷新删掉盘号后再请求；下单不再带会员选出的盘 |
| `daxin-member/webroot/game-assets/type1/Scripts/module.js` | 与可读 `bet.js` 同一处语义 |
| `daxin-member/webroot/g/Scripts/module.js` | type1 的回退副本，改后与 type1 字节相同 |

两份 `module.js` 都是 55035 字节，SHA-256 都是 `31969cfa7ad0b8b9672778c84704bd570ac2cee7b83bb9fc970d466b5b6eca59`。`cmp` 结果是 IDENTICAL，见 `module-copies.txt`。type2、type3、type4 原来没有这个下拉，没有新增，工作区相对基线也没有这三份文件的差异。页面上的换盘入口只在会员 2002 页，代理页和监控下拉没有动。

`tests/test_member_settings_write_flow.py` 没有「切到 B 盘仍成功」的下注锁定。它锁的是个人资讯多盘列，属于第二段，所以这个文件没有改。

## 测试

先写失败用例再改产品。修复前：

```text
python3 tests/test_dobet_write_flow.py DoBetWriteFlowTest.test_requested_handicap_keeps_current_plate_snapshot DoBetWriteFlowTest.test_current_plate_is_first_authorized_when_set_does_not_start_at_a DoBetWriteFlowTest.test_water_rows_do_not_grant_b_without_matching_earn_and_parent
```

通过 0，失败 5，跳过 0。授权含 A/B 时请求盘 2，展示盘是 2、赔率是 1.9399，不是当前盘 1 的 1.9827。授权集合是 `[2, 3]` 时请求盘 3，返回盘 3。未授权请求返回 `无此盘口权限`。原文在 `unit-before-sim.txt`。

```text
DAXIN_RUN_DB_TESTS=1 /usr/local/go/bin/go test ./internal/bet/ -count=1 -run TestRequestHandicapDoesNotOverrideAccountPlate
```

通过 0，失败 1，跳过 0。账户盘是 1、请求盘是 2 时，报价盘是 2、赔率是 1.9399。原文在 `unit-before-go.txt`。

修复后：

```text
python3 tests/test_dobet_write_flow.py -v
python3 tests/test_member_settings_write_flow.py -v
python3 tests/test_2202_go_quote_overlay.py -v
DAXIN_RUN_DB_TESTS=1 /usr/local/go/bin/go test ./internal/bet/ -count=1
```

| 命令 | 通过 | 失败 | 跳过 |
|---|---:|---:|---:|
| `tests/test_dobet_write_flow.py` | 13 | 0 | 0 |
| `tests/test_member_settings_write_flow.py` | 10 | 0 | 0 |
| `tests/test_2202_go_quote_overlay.py` | 6 | 0 | 0 |
| `go test ./internal/bet/` | 78 | 0 | 4 |
| 合计 | 107 | 0 | 4 |

Go 的 4 个跳过都是原有环境门，不在这次改动里：`TestOfficialDrawDrill`、`TestOfficialDrawDrillColdBacklog` 要私有开奖库，`TestConcurrentConfirmationReceipt` 要 `isolated-go-tests`，`TestWayBetPGConcurrentClaimAndRollback` 要一次性的 `daxin_s6_*` 库。原文在 `unit-after-*.txt`。没有跑 `tools/run_full_regression.py`。`node --check` 通过了 `bet.js` 和两份 `module.js`，`python3 -m py_compile shared/sim.py` 通过。没有开浏览器，也没有重启会员服务；页面改动只对了源码和语法。

## 这一段没有做的事

第二段没有提前做：没有收个人资讯的多盘列，没有改 `api_personal_info`。`shared/sim.py` 的差异只落在 `api_bet_data`、`place_bet`、`api_do_bet`。

第三段没有提前做：没有改代理退水页，没有改 `EarnWaterHandicap` 回填，没有改 11 级保存允许多个 `HandicapIds` 的规则，没有删 gap 或退水格，没有改结算公式，没有重算旧注，没有改 `odds_matrix`、`account_water`、`game_odds_overrides`，没有改监控看盘下拉。搬迁导入仍按历史注单上的盘号记账，那不是会员自己换盘。

sim 的 `_go_quote_overlay` 仍把 `handicap_id` 放在未登录的 `/api/bet/quotes` 查询里。Go 现在忽略这个查询，未登录报价按盘 1。隔离覆盖测试仍通过，因为它们核对的是查询前缀和模拟响应。会员自己的下注和报价已经按当前盘。
