# RIZ-1313 候选

一条历史，两类修复。重复登录沿用已有提交，本分支只在其上补未列出写路径。

## 提交

- 基线 `42aaf9bc0ba9d9dc964687997bd87ad23c0179a9`
- 重复登录 `97756184ac83dc706e992b740d7c8ab603ae21c0`（`local/backend/RIZ-1313/fix-admin-duplicate-login-revoke`，父提交即基线）
- 未列出写路径 `666c3ee97f570b84f7f41adc8bf2f801fb015549`
- 本报告随证据提交落在写路径提交之后。候选代码是 `666c3ee97f570b84f7f41adc8bf2f801fb015549`，其树同时包含两类修复。

没有推送，没有合并。先前在本工作区另做的一套重复登录实现没有保留，避免和第二套会话字段并行落地。

## 修复要点

重复登录（`97756184`，本轮未改）：

- 管理桥接仍是公司 id `0`、账号名为空。操作员记在会话行 `OperatorAccount`。
- 同一公司操作员再次登录只撤销自己的旧管理桥接。其他操作员、没有操作员标记的管理会话、代理和会员会话保持有效。
- Go 仍按撤销标记拒绝旧桥接，接受的管理桥接仍是 id `0`、空账号名。

未列出写路径（`666c3ee`）：

- 管理、代理、会员三端在模拟处理返回空且没有样例文件时，`POST` 返回 HTTP 200、`Status` 2、`Data` 为「不支持此操作」。
- 覆盖直连和 `/(S(synthetic))` 前缀的 `/Member/NotImplemented`、`/Monitor/NotImplemented`，共 12 个请求。
- `GET` 回退仍是原来的通用成功包。已支持业务和 S6 子路径仍返回 `Status` 1。
- 代理空表单 `DoSaveDraw` 在未设且未跳过安全码时仍返回 `Status` 8。没有改产品断言，也没有改把该结果当成 2 的驱动。

## 命令

```bash
python3 tests/test_riz1313_unlisted_writes.py -v
python3 tests/test_riz1313_admin_duplicate_login_revoke.py -v
python3 tests/test_agent_safe_code_f7.py -v
cd daxin-server && /usr/local/go/bin/go test ./internal/auth/ -count=1 -v -run 'TestAdminBridgeKeepsCompanyIdentityWhenOneOperatorIsRevoked|TestActiveBridgeSessionRequiresLiveIssuerBoundState'
```

## 计数

| 记录 | 结果 |
|---|---|
| 写路径修复前 | 4 项：3 过，1 败，0 跳过。失败项是登录后的 POST 仍等于通用成功包，先停在管理端 `/Member/NotImplemented` |
| 写路径修复后 | 4 过，0 败，0 跳过 |
| 已有重复登录测试 | 1 过 |
| 代理安全码 | 12 过，含 `test_state_machine_eight_skip_seven_flow` |
| Go 桥接 | 2 过：`TestActiveBridgeSessionRequiresLiveIssuerBoundState`、`TestAdminBridgeKeepsCompanyIdentityWhenOneOperatorIsRevoked` |

写路径测试登录的是管理操作员 `Qa1313-Write`、代理 `zzk688`、会员 `huiyuan1111`。12 个 POST 都不改 `state` 和 `bets` 字节。保留成功的路径是三端 `POST /FollowBet/GetFollowBetList`、会员 `POST /WayBet/List`、三端 `POST /Member/GetLoginLog`，以及带前缀的跟投列表和方式投列表。三端 `GET /Report/NotImplemented`（直连和前缀）仍是 HTTP 200、`Status` 1。安全码 8 走 `sim.handle('/Member/DoSaveDraw')`，会员 `4327465` 清掉安全码标记后仍是 `{'Status': 8, 'Data': ''}`。

重复登录测试仍用 `Qa1313-Operator-A` / `Qa1313-Operator-B`：同一操作员旧桥接撤销，另一操作员、未标记管理会话、代理和会员会话仍有效。Go 单测用撤销标记拒绝旧桥接，新桥接和另一操作员桥接仍解析为 id `0`、空账号名。

## 未验证

- 没有重启共享 Go 或三端 sim，没有打 nginx，没有访问真实站。
- 没有重跑 Go 的 `/Report/GetReportLimitDays`，也没有重跑 Go 上未知 `/Report/NotImplemented` 的 404。本轮没有改 Go。
- 没有跑完整的 95 项 Python 回归。
