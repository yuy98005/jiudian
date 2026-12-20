# 大信项目操作手册（持久知识，先读这份）

> 本文件是**操作层事实源**：环境、命令、红线、架构真相、已知陷阱。
> 当前顺序看 `docs/design/alignment-plan.md`（先前端、再接口取证、后对拍）；细项看 `docs/daxin-map/project-backlog.md`；过程流水账在 `PROJECT-NOTES.md`（只查证用）。
> 账号/权限/取证纪律看 `.devin/skills/daxin-accounts/SKILL.md`。

## 〇、角色会话入口（最高优先级）

**用户开 8 个会话当 8 个角色用。会话开头只会收到一个角色名**（如「测试员1」「前端技术2」「后端员」「运维」）。
收到角色名后你必须**立即调用 `daxin-roles` skill**（它在 available_skills 里），按里面的派遣协议执行：
读角色卡 → 3 行内确认身份 → 立刻用工具开工 → Linear 领单改 In Progress。
**禁止反问、禁止只复述不行动。**

变体叫法都能认：测试员1=测试1=管理端测试，前端技术1=前端1，以此类推。

---

## 一、项目方向（用户定案，不得推断）

- **终点 = 用户自己接后端上线运营**（合法国家）；sim 是过渡替身 + Go 后端蓝本，不是终点
- 纯信誉记账：不接支付，资金线下结算；信用模式每日重置额度，现金模式用完即止
- 开奖接官方（已强制 `official`），漏期补取，单期失败不阻塞后续
- 用户带大信现成业务搬家：代理树/会员/信用余额整体迁移，大信侧严格只读

## 二、环境速查

| 项 | 值 |
|---|---|
| 工作目录 | `/opt/workspaces/other-project`（**每次操作前先 `pwd` 确认**，shell 偶发漂移到 `/opt/cdnfly` 那是另一个项目） |
| sim 端口 | 管理 18082 / 代理 18083 / 会员 18084（member server 必须 `PORT=18084` 启动，默认会起错成 18082） |
| Go 服务 | `127.0.0.1:19000`，二进制 `/opt/ops/bin/daxin-srv`（**不要放 /opt/ops/tmp，会被清理**——2026-12-10 事故：tmp 被清空后进程靠内存残影运行），直起进程无 systemd |
| nginx 入口 | `*.hq888888.cc`（本机 80），配置 `/etc/nginx/conf.d/hq888888.conf` |
| 数据库 | PostgreSQL `daxin` 库（本机），`sudo -u postgres psql -d daxin` |
| 凭据 | `/opt/ops/secrets/daxin.env`（真实站密码）+ `daxin-go-runtime.env`（DB密码/AdminToken/Bridge/DrawProxy）**只读键名不读值进对话** |
| Go 工具链 | 系统 `/usr/bin/go` 是 1.18 太旧；**用 `/usr/local/go/bin/go`（1.27.5）**；`go.mod` 版本 `1.23`（向后兼容） |
| 角色调度台 | `python3 tools/devin_dispatcher.py --host 127.0.0.1 --port 18765`（必须在会话内运行）；公网入口 `https://devin-dispatch.hq888888.cc`，nginx 模板 `deploy/nginx/devin-dispatcher.conf`，Basic Auth 用户 `devin`、密码=调度台令牌（同时作为应用登录）；令牌 `/opt/ops/secrets/devin-dispatcher.token`，配置 `/opt/ops/devin-dispatcher/roles.json`，日志 `/opt/ops/devin-dispatcher/logs/`；只调度既有角色会话，busy 自动跳过。无人值守权限在本机 `.devin/config.local.json`：放行必要 Linear 写、git add/commit 和常用只读命令，禁止 push/reset/rm |

## 三、常用命令

```bash
# 全量回归使用 tests/precheck-resources.md 中独立冻结的五个参数
tools/precheck/next.sh rehearse "$TRIAL" "$BASE" "$CANDIDATE" "$TREE" "$PATCH_SHA256" full

# Go 构建+测试（含 PG 集成测试需加环境变量）
cd daxin-server && /usr/local/go/bin/go test ./...
set -a; source /opt/ops/secrets/daxin-go-runtime.env; set +a
DAXIN_RUN_DB_TESTS=1 DB_HOST=127.0.0.1 DB_USER=daxin DB_NAME=daxin /usr/local/go/bin/go test ./internal/... -count=1
cd daxin-server && /usr/local/go/bin/go build -o /opt/ops/bin/daxin-srv.new ./cmd/server

# Go 重启（kill + 启动脚本）
# 铁律：服务一律会话内运行（exec shell_id），禁止 nohup+disown 脱离会话（用户明确要求）
ps aux | grep "bin/daxin-srv" | grep -v grep | awk '{print $2}' | xargs -r kill; sleep 2
mv /opt/ops/bin/daxin-srv.new /opt/ops/bin/daxin-srv
# 在持久 shell 会话里跑（tty/持久 shell_id，日志直接可见）：
#   /opt/ops/daxin-go-start.sh
# 验证：curl -s http://127.0.0.1:19000/healthz
# 注意：不要 `pkill -f daxin-srv`——会匹配到 shell 命令本身误杀

# sim 重启（改了 shared/sim.py 必须重启对应端才生效）
# 三端都是 python3 server.py，按端口找 pid：ss -ltnp | grep 1808x

# Go DB 查询
sudo -u postgres psql -d daxin -c "..."

# QA 隔离环境：三组独立 sim（端口 181xx/182xx/183xx），可独立重置
python3 tools/qa_env.py start 1|2|3|all   # stop/reset/status 同理
# 细节见 docs/design/routing-map.md

# QA 测试账号：幂等创建 sim + Go 双写，密码只写 secrets 文件
python3 tools/seed_test_accounts.py
# 验证三端登录（走本机 nginx + Host 头，不能直连公网域名）
python3 tools/verify_qa_accounts_login.py
# 运维账号交接收敛复核（本地/真实账号、权限、泄露扫描；不输出密码）
python3 tools/verify_qa_account_handoff.py
# QA 隔离环境运维复核（不踢在用会话；group9 canary 测登录/隔离/reset）
python3 tools/verify_qa_env_acceptance.py
# QA 隔离环境 Go 写穿阻断复核（group9 canary；验 FastClose/调赔本地生效但 Go 不变）
python3 tools/verify_qa_go_sync_isolation.py

# 三分流测试门禁：sim、Go+PostgreSQL、浏览器混合路由分别落证据
# 浏览器 lane 自动 reset/stop QA canary group9；需要 nginx 精确 gate-* 入口
#（模板 deploy/nginx/hq888888-test-gate.conf，本机已装 /etc/nginx/conf.d/ 同名文件）
# sim 和隔离 Go 经预检入口运行。另有授权的浏览器门禁单独执行。
python3 tools/run_test_gate.py --lanes sim,go --precheck-chain "$TRIAL" "$BASE" "$CANDIDATE" "$TREE" "$PATCH_SHA256"
```

## 四、架构真相（nginx 路由矩阵，2026-12-10 现状）

| 域 | 路径 | 后端 | 说明 |
|---|---|---|---|
| api.hq888888.cc | / | **Go** | |
| 代理/管理域 | `/Report/*`、`/ProfitReport/GetInit` | **Go** | 含 `/(S(x))/` 前缀；路由存在不等于每个接口已实现 |
| agent.hq888888.cc | 其余路径 | **sim 18083** | 包括监控和调赔 |
| admin/manage.hq888888.cc | 其余路径 | **sim 18082** | 包括监控 |
| 会员域 | /Bet/DoBet | **Go**（注入 X-Game-Id） | 含 cookieless `/(S(x))/` 变体 |
| 会员域 | /api/、/ws/ | **Go** | |
| 会员域 | **其他全部** | **sim 18084** | GetBetData/余额/历史/个人资讯仍走 sim |

**关键不一致**：会员看到的赔率/期号来自 sim，但下注走 Go——两边数据源不同。
代理端 sim 的 FastClose/FastOpen 已写穿 Go `game_controls`（`_go_control_sync`）；
主共享环境的代理调赔（UpdateOdds）也已批量写穿 Go `game_odds_overrides`
（`_go_odds_sync`，2026-12-11 验收 `capture-evidence/backend-odds-write-through/result.json`）。
QA 隔离 sim 不写穿 Go；写穿失败会静默降级，上线前仍需补偿/告警。

## 五、Go 后端现状（2026-12-10）

已有：auth（JWT+bcrypt）、draw（official+history backfill）、bet（单事务扣款/快照/连码结算）、
settlement（会员派彩/退水、各级分账）、主报表与下钻、监控读接口、odds admin、game_controls、admin accounts 只读、WS 推送。

**未做 / 与真实业务不符**（详见 docs/roadmap.md）：
1. 各级占成/分账已落 `bet_shares` / `bet_share_results` 并有黄金测试（18/18 行），主报表聚合已实现；赔率差分配（Q2）和拒单文案/顺序（Q5）待取证。
2. 会员读写统一：GetBetData/余额/历史/个人资讯切 Go
3. 调赔联动剩余：写穿失败补偿/告警、调赔审计与会员读源统一（主共享写穿已通）
4. 管理端业务接口：剩余报表、监控接线、设置/权限/公告/日志
5. 生产防线：密码哈希批量重置、dev 空密码开关审计

## 六、业务规则（先读 docs/business-model.md）

文档入口 `docs/README.md`；业务规则唯一事实源是 `docs/business-model.md`；九游戏数据 `docs/data/game-catalog.json`；结算规格 `docs/design/settlement-spec.md`（层级、账户、九游戏、盘口赔率退水、占成、结算公式、报表、风控、运营管理、用户决策、待确认问题）。这里只列最容易写错的几条：
- 退水三套：标准 0.865/3.005/3.865/0.895/2.895/3.895/0.985/2.985/3.985；**快乐彩连码 8.6/8.9/9.8**；**快三 0.85/2.85/3.85/0.87/2.87/3.87/0.86/2.86/3.86**
- 盘口赔率 = A 盘赔率 + Gap，Gap 逐格存（不能只靠公式）；会员实际退水可低于盘口满水，差额归上级
- 占成：TotalHoldRate 是"本级及下级合计"；上级在下级线上的占成**按每个游戏单独设**；每注各级实际占成合计 = 一级线总占成
- 每级按占成分担 (会员输赢 + 会员退水)；上下级按上级给的线退水率结账（佣金差）；赔率差只在赢注产生
- 报表"上缴(%)" = 本行占成上缴 ÷ 全部行合计；总盈亏 = 盈亏 + 赔率差

## 七、红线与纪律

1. 管理端真实站**严格只读**；代理/会员授权树可完整操作。**真实下注自主预算（2026-12-11 用户批准）**：每周净成本 ≤ 30 元内自主决定不用逐笔请示（净成本=注额−派彩，自然周重置）；单笔只用最低注额、只在授权树 QA 会员账号；**逐笔记账 `docs/daxin-map/real-bet-ledger.md`**（下注即记，结算补盈亏）；周预算用尽或累计净成本逼近 200 元硬顶→停手请示；不追注、不连扫、非取证目的禁注。当前已用约 4 元
2. 凭据不落盘/日志/笔记/截图；从 `/opt/ops/secrets/daxin.env` 读
3. 真实站取证：低频单会话、抓完登出。**管理端无头登录已验证可行（2026-12-11）**——真正的卡点是入口页 kkf2258.net 的百度验证码风控（测速 token 出不来），不是登录本身。模式：**全自动化**——tokened 登录 URL 已存 secrets `DAXIN_ADMIN_LOGIN_URL`（token 按用户判断长期有效且登出后可复用，2026-12-11 二次登录实测通过），`capture_real_admin_h1.py` 无参数即可无头直入、只读抓取、自动登出。凭据同文件保护（token 只开登录页，进门仍需密码）。**万一失效**：脚本按纪律不重试直接退出→请用户重发一条 URL 更新该键即可。验证码是平台风控，**不得自动破解**
4. 改 sim 后重启对应 server；改 build 源必须重新 build + 跑 `test_build_idempotent`
5. **回归通过 ≠ 验收完成**；python 95/95 是 sim 测试，Go 冒烟覆盖另算；证据必须落盘 `capture-evidence/`
6. 测试用 `tools/local_sim_harness.py` 隔离 state（备份/恢复 shared/state.json+bets.json）

## 八、已知陷阱（踩过的坑）

- **本地验证不要直连 `*.hq888888.cc`**：这些域名公网解析到 Cloudflare，非浏览器 UA 直接 403 `error code: 1010`。本机验证一律 `http://127.0.0.1` + `Host: <域名>` 头
- **仿真 API body 是表单不是 JSON**：server.py 用 `parse_qs` 解析，`{"Info":...}` 这种 JSON body 会得到“加密参数错误”；要 `Info=<RSA hex>` 的 urlencoded 表单
- **shell cwd 漂移**：偶发跳到 `/opt/cdnfly`（另一个项目，已被删），写文件**一律用绝对路径**——相对路径会在已删除目录的幽灵 cwd 里写丢文件（2026-12-10 实际踩过：patch 显示成功但文件没变）
- **迁移手动应用**：`sudo -u postgres psql -d daxin -v ON_ERROR_STOP=1 -f daxin-server/migrations/00xx.sql`；**新建表必须 `ALTER TABLE x OWNER TO daxin`**，否则 daxin 角色读写拒绝（0012 踩过）
- **金额精度**：全部 NUMERIC(18,6)（0013 起），真实站派彩不按 2 位舍入（member_result=1.8454 实测）；率值一律百分数（50=50%，0.865=0.865%）
- **期号相位差**：2001 与 2300 OpenPhase 差 60 秒，跨游戏测试必须找双开盘窗口（test_fastclose 曾因此 flaky）
- **签名篡改测试**：末位字符若本就是 '0' 则篡改无效，要翻转末位（test_member_session_cookie_security 曾 flaky）
- **H5 注单取消路径**：Layout_1 弹层的 X/“放弃”都会先弹“确定取消这些注单吗?”；确认才清空，点“取消”保留选注和金额，行内 X 可直接删除该项。Layout_2 是内联注单条“取消”。不要再按“无取消按钮”理解。
- **PC 关闭确认层后 item 保持选中**：重开时不能重复点击（会取消选中）
- **Go 停押文案**是"该游戏已人工收盘"≠ sim 的"已封盘"
- **快乐彩 4002 盘口**被计入两个分类，SumMoney 分类总和会翻倍——核对用行级 TotalMoney
- **2301 在"更多游戏"溢出菜单**，不在默认可见列表
- **官方开奖走代理** `DAXIN_DRAW_OFFICIAL_PROXY`（直连被 Cloudflare 403）
- **Go/sim 管理令牌一致性**：`daxin.env` 与 `daxin-go-runtime.env` 的 `DAXIN_ADMIN_TOKEN` 必须一致；轮换后要重启 Go 与主 sim。2026-12-11 已轮换公开默认值并验证写接口旧值 401
- **sim 启动必须带桥接密钥**：`/opt/ops/daxin-start.sh` 已 source 两个 secrets 文件；手工重启 sim 若不带 `DAXIN_SESSION_BRIDGE_SECRET`，登录签不出 `daxin_go_session`，切到 Go 的报表/下注接口全部 401。该脚本已改为 foreground `exec`，必须在持久 shell 会话运行，禁止再加 nohup
- **Python 函数不能定义在 `serve_forever()` 之后**：模块执行会阻塞在 main 块，后面的 def 永远不生效（本轮踩过：桥接 cookie 一直不签发）
- **sim 经 nginx 访问是"代理模式"**：带 `X-Forwarded-For` 时登录走严格校验，开发短密码（如 `x`）只在直连 1808x 生效；用浏览器/真实密码不受影响
- **Playwright `context.request` 不继承 Chromium `--host-resolver-rules`**：会按系统 DNS 走公网。混合路由脚本里浏览器页面可用 resolver；带 Host 语义的非页面请求必须 `urllib` 固定 `127.0.0.1 + Host` 后再把 cookie 注入 context（2026-12-11 踩过）
- **测试门禁不要用非标准端口域名**：原版 TestSpeedAI 生成入口链接只拼 host 不保留 `:18080`，会跳回 80 端口主共享环境；要用 port 80 的精确 `gate-member/gate-agent/gate-manage.hq888888.cc` server_name 覆盖通配 server（2026-12-11 踩过）

- **管理端入口页风控**：kkf2258.net 入口提交进入码后会触发百度验证码（seccaptcha），测速 token 不出——用用户给的 tokened 登录 URL 绕过入口流程，别在入口页死磕（2026-12-11 踩过）

## 九、验收证据索引（本地仿真+Go部署，非真实站）

| 范围 | 证据 |
|---|---|
| 会员 PC 九游戏下注 9/9 | `capture-evidence/local-verification/member-dobet-game-<id>.json` |
| H5 九游戏下注 9/9 | `capture-evidence/local-verification/h5-dobet-game-<id>/result.json` |
| H5 布局+窄屏 7/7 | `h5-layout-narrow/result.json` |
| 取消/错误/重开 9/9 | `cancel-error-reopen/result.json` |
| 资源加载 PC127/H5 84 全200 | `resource-load/result.json` |
| Go 停押拒单端到端 9/9 | `go-ui-stopbet-e2e/result.json`、`go-deploy-stopbet/result.json` |
| 三分流测试门禁（sim/Go/浏览器） | `capture-evidence/local-verification/test-gate/gate-result.json` 与各 lane 子目录 |
| QA 隔离 Go 写穿阻断 | `capture-evidence/local-verification/qa-go-sync-isolation/result.json` |
| 迁移演练（隔离库） | `python3 tools/migrate_sim_to_go.py --state <脱敏快照>` 默认只预检；实际导入必须同时指定 `--state` 和 `--apply --db daxin_rehearsal_<name>`，不得用共享库 |

真实站下注证据只有：2001 直接下注、2002 跨期方式投。**其余 7 游戏真实站下注未验**。
