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

## 同站跟投（S6/G）

在隔离 dev 验证时，先应用 `daxin-server/migrations/0019_followbet.sql`，再启动包含 G 的 Go 构建。`0018` 为并行方式投预留；不要重用其他迁移的版本号。Go 进程会自动消费同库的跟投日志队列。

- 后端回环验证：在 `daxin-server` 运行 `DAXIN_RUN_DB_TESTS=1 go test ./internal/bet -run TestFollow -count=1 -v`（`DAXIN_DATABASE_URL` 指向已加载九游戏目录的私有 PostgreSQL；不要用共享库）。测试使用真实 HTTP listener、合成账户和冻结期，验证代理表单 → 会员 DoBet → 复制订单 / 扣款 / 分账 / 结算。
- 浏览器联调：在专用 dev 代理 nginx server 中引入 `deploy/dev/followbet-nginx.inc`，将整个 `/FollowBet/` 接口组切到 Go；代理页面、登录仍由 sim 服务。代理桥接 cookie 必须是同一 dev 状态文件中的活动会话，原账号须与 Go 一致。
- 原模板使用加密 `Info`。dev 的 `run-go.sh` 从与 sim 一致的 `code.env` 读取代码树，把该树的 `shared/local_rsa_private.pem` 路径交给 Go。切换 dev 树前，确认本地私钥存在、权限为 `0600`，并与该树浏览器模板的公钥匹配；不能只生成新私钥而保留旧模板公钥。已有服务须安装新版 dev 启动脚本后重启才生效。新增时所填会员密码必须与 dev PG 已配置的 bcrypt 哈希相符；仅支持 sim 登录的空哈希种子不满足条件。编辑已有会员时可按模板提示留空，不得用 `MemberId` 代替原生验收。私钥、密码、安全码及 `Info` 不进入仓库、日志或证据。
- 在同一个专用 dev 代理 `server` 中引入 `agent-report-nginx.inc`（使用已有的 `daxin_dev_go` upstream），只把普通报表的初始化、游戏/期号、汇总、会员汇总和逐注明细路由到 Go；登录、页面、其他报表族与即时监控仍用原路由。安装前 `nginx -t`，不得加入共享代理 `server`。会员 DoBet、报表及账本回读必须指向同一 Go 数据库。
- G 不重启常驻 dev、不安装网关。真实浏览器及监控/报表展示由 J 在 I 冻结样本后复验。
