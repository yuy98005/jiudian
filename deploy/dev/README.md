# 常驻 dev 环境（daxin_dev + dev Go 19100 + dev sim 18682-18684）

开发环境纪律：这里随便折腾、随便搞坏，`tools/dev_env.py reset` 一键恢复。
共享环境（`daxin` 库 / 19000 / 1808x）绝不从 dev 写入。

## 组成

| 项 | 值 |
|---|---|
| 数据库 | PostgreSQL `daxin_dev`（同机集群，独立库） |
| Go | `127.0.0.1:19100`，`DAXIN_DRAW_SOURCE=local`，独立管理令牌/桥接密钥 |
| sim | admin 18682 / agent 18683 / member 18684，状态 `/opt/ops/daxin-dev/{state,bets}.json` |
| 服务 | `daxin-dev-go.service`、`daxin-dev-sim@{admin,agent,member}.service` |
| 密钥 | `/opt/ops/secrets/daxin-dev.env`（600，只存 dev 令牌与桥接密钥；DB 密码复用共享运行时文件） |
| 代码树 | `/opt/ops/daxin-dev/code.env` 的 `DAXIN_DEV_CODE`，默认集成工作树 |

## 常用命令

```bash
python3 tools/dev_env.py status            # 服务/端口/库计数
python3 tools/dev_env.py use <代码树>      # dev sim 切到候选工作树
python3 tools/dev_env.py redeploy <代码树> # 从代码树构建 Go 并重启全部
python3 tools/dev_env.py reset             # 重建库+目录+账户树+sim 状态（含属主修复）
python3 tools/dev_env.py smoke             # 登录→下注→扣款→开奖结算→核对
```

## 账户

| 账号 | MemberId | 层级 | 说明 |
|---|---|---|---|
| devagent | 10001 | 一级代理 | 占成 100 |
| devsub / devsub2 | 10002 / 10003 | 二级代理 | 占成 90 / 80，两条互不隶属分支 |
| devuser01 / devuser02 / devuser03 | 20001 / 20002 / 20003 | 会员 | 信用 1000，MoneyType=1；20003 在 devsub2 分支 |

读源策略 `dev-all-go`（go，priority 300）覆盖全部账号。

## 注意

- 迁移以 postgres 执行后必须把 public 表/序列属主改回 `daxin`，否则 Go 报 `permission denied`；`reset` 已内置。
- dev sim 的 `DAXIN_GO_BASE_URL` 固定指向 19100：写穿（调赔/开关盘/配置）只进 dev Go，不进共享。
- redis 与共享同实例但只用于 `/readyz` ping，无键写入；将来 Go 真用 redis 时必须给 dev 独立实例。
- 会员 API 直连调试时 cookie 用 `entry_security.issue_member_session(member_id, sid)` 签名值，原始 sid 会被 302。

## S6 方式投联调

仅在候选代码已构建、`0018_waybet.sql` 已应用到 dev 库后，将
`deploy/dev/waybet-nginx.inc` 包含到 18690 的会员 `server` 中。该片段把整组
方式投 API（含 cookieless 路径）送到 `daxin_dev_go`，不改页面、静态资源或共享路由。
`redeploy` 不应用数据库迁移；使用已有 dev 库时先单独执行增量迁移。不要把该片段
只接一部分接口，也不要把方式投 API 的请求回退到 sim。已有 sim 方案不会自动迁到 Go。

也可使用单独的 `daxin_s6_*` 测试库，按 `reset` 的迁移、目录数据和属主步骤初始化，
设置 `DAXIN_DATABASE_URL` 后运行 `DAXIN_RUN_DB_TESTS=1 go test ./internal/bet -run '^TestWayBet'`。
并发测试会创建合成注单，且只在这一命名空间内运行；不要把数据库连接指向共享库。
