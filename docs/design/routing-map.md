# 路由与数据源核清（RIZ-1277，2026-12-11）

> 测试看页面之前先查这张表：**你看到的页面数据来自 sim 还是 Go，决定了差异该记给谁。**
> 事实源是 `/etc/nginx/conf.d/hq888888.conf`；改动后必须重核本表。

## 一、主共享环境（经 nginx，`*.hq888888.cc`）

| 入口 | 路径 | 后端 | 测试注意事项 |
|---|---|---|---|
| `agent.hq888888.cc` | `/Report/*`、`/ProfitReport/GetInit` | **Go+PG** | 报表页数据是 Go 算的；其余页面全 sim |
| `agent.hq888888.cc` | 其他全部 | sim 18083 | 账户/监控/调赔/即时注单都是 sim |
| `admin/manage.hq888888.cc` | `/Report/*`、`/ProfitReport/GetInit` | **Go+PG** | 公司视角报表（member_id=0） |
| `admin/manage.hq888888.cc` | 其他全部 | sim 18082 | |
| 会员域 `hq888888.cc` / `member.hq888888.cc` / 九游戏子域 | `/Bet/DoBet`（含 `/(S(x))/` cookieless 前缀） | **Go+PG** | 下注成交、扣款在 Go；游戏子域由 nginx 注入 `X-Game-Id` |
| 会员域 | `/api/`、`/ws/` | **Go+PG** | |
| 会员域 | 其他全部 | sim 18084 | **赔率/期号/余额/历史仍是 sim** |
| `api.hq888888.cc` | 全部 | Go | |

2026-12-11 匿名无登录实测复核：报表/cookieless 报表返回 Go 401 JSON，`/Bet/DoBet` 返回 Go `token 无效`，`/api/draw/current` 与 Go 直连一致，根路径仍返回 sim HTML；证据 `capture-evidence/backend-routing-review/result.json`。

**关键不一致（已知，对拍单 RIZ-1304 覆盖）**：会员页面显示的赔率/期号来自 sim，下注却走 Go——
两边读源仍未统一。主共享环境的代理调赔已批量写穿 Go `game_odds_overrides`
（2026-12-11 证据 `capture-evidence/backend-odds-write-through/result.json`；QA 隔离 sim 不写穿；
写穿失败静默降级），但会员展示/成交仍可能因其他 sim/Go 读源差异对不上。测会员端先核对这个已知边界，不要重复记单。

## 二、QA 隔离环境（直连端口，不经 nginx）

| 组 | admin | agent | member | 数据源 |
|---|---|---|---|---|
| group1（管理端组） | 18182 | 18183 | 18184 | **全部 sim**（独立 state） |
| group2（代理组） | 18282 | 18283 | 18284 | 全部 sim |
| group3（会员组） | 18382 | 18383 | 18384 | 全部 sim |

- 隔离环境是**纯 sim**：没有 nginx，报表也走 sim 的 mock，不代表 Go 行为。
  要验证 Go 报表页，用主共享环境（上表第一节）。
- 管理端游戏 iframe 上下文（RIZ-1333）：显式 `GameId` 优先；监控请求不带游戏号时，应用从游戏 iframe 的 `Referer` 补足后传给 sim。一次性隔离 HTTP 验证 2202 `GetPageInit` / `GetPageRefresh` 返回 11 个快乐彩汇总项，显式指定 2001 或无游戏上下文则返回 4 个赛车汇总项。此验证只覆盖 API，不替代 RIZ-1327 的九游戏浏览器点击及 `Global.GameId` / `GameType` 验收。
- 状态文件 `/opt/ops/qa-env/groupN/state.json`+`bets.json`，互不污染；
  基线 `/opt/ops/qa-env/baseline/`（含 QA 账号，2026-12-11 快照）。
- 管理：`python3 tools/qa_env.py start|stop|reset|status N`；`reset` 回基线。
  `snapshot` 会把当前共享 state 固化成新基线（小心：会把脏数据带进基线，非必要别用）。
- 运维复核：`python3 tools/verify_qa_env_acceptance.py`；不登录在用 group1-3，
  另起一次性 group9 canary 验证登录/隔离/reset 并清理，证据在
  `capture-evidence/local-verification/qa-env-acceptance/result.json`。
- 账号密码同主环境：`/opt/ops/secrets/daxin-sim-test-accounts.env`。
- 每组三端互相同步（同一份 state），跨组完全隔离。

### RIZ-1310 浏览器门禁 canary（group9 + gate-* 域名）

- `python3 tools/run_test_gate.py --lanes browser` 会每次 `reset 9` 到基线、跑完后 `stop 9`，不给测试组占用。
- nginx 另有精确 server_name：`gate-member/gate-agent/gate-manage.hq888888.cc`（模板 `deploy/nginx/hq888888-test-gate.conf`，本机 `/etc/nginx/conf.d/` 同名）。路径分流复刻主共享环境，但 sim 上游固定到 group9；Go 仍是本机共享 19000。
- 只能用 port 80 的精确 gate-* 域名，不要用 `:18080`：原版测速页生成链接不保留非标准端口。
- 会员 DoBet 探测只用 0 元非法注验证身份/参数链，不产生真实扣款注单。
- 同组 `start/reset/stop` 与浏览器门禁共用 `/opt/ops/qa-env/groupN.lock`。门禁从 setup 持有到 teardown；冲突会报 `QA groupN is busy`，不会执行竞争方的 setup/teardown。不同组使用不同锁；独立门禁请用不同 `--outdir`。
- 排查占用：用 `lslocks` 查上述锁文件，再用 `python3 tools/qa_env.py status N` 查看进程。等待持有方退出后重试；不要删除锁文件。若进程被强制终止，先确认锁已释放，再对一次性槽位执行 `stop N`。复验命令：`python3 tools/verify_qa_slot_lock.py`（仅使用 group91/92）。

### RIZ-1334 固定时钟样本

- 参数表：`tools/qa_fixed_clock_samples.json`。日期和时间均为 `Asia/Shanghai`；`open/preclose/closed/next` 分别是本期开盘、封盘前一秒、封盘边界、下一期开盘。
- 复跑：`python3 tools/verify_qa_fixed_clock.py`。脚本持有 group93 槽位锁，两次分别用独立临时 state/bets，调用 sim 时钟接口并比较期号、封盘状态和倒计时；不启动 HTTP 服务，不连 Go，不改组目录。会员端复用样本时也只向自己的隔离 state 注入 `time_freeze_by_game`，不改宿主机时钟。

### RIZ-1313 本机发布路由复核

- RIZ-1339/1340 的 Go 环境预检：`bash tools/verify_draw_recovery_1312.sh isolated-ready <commit>`。从指定已提交版本构建 Go 并应用同版本 schema；使用临时 PostgreSQL Unix socket、临时回环 Redis、回环 Go 和本地模拟开奖。检查 `/readyz` 后退出并清理。该命令不加载现网配置，不会启动 sim 或 nginx，也不验证登录、会话撤销或正式发布配置。
- 候选 Go 回归：`python3 tools/run_test_gate.py --lanes go --isolated-go-revision <commit> --outdir <独立证据目录>`。临时 PostgreSQL 只监听私有 Unix socket，使用同一提交的迁移、游戏目录和黄金样本，不读取共享 Go 配置；门禁仍检查必跑用例，缺失或跳过视为失败。

- `127.0.0.1:18081` 仅识别九个数字游戏 Host 及代理、管理端的三个 Host。数字域只放行 H5 首页读取和 DoBet 路由探测；代理和管理端只放行两个报表认证探测，不转发 Cookie、Authorization 或管理令牌。未知 Host 返回 421，其余未放行路径返回 501，不回落到 sim。
- DoBet 探测不向 Go 转发 Cookie 或 Authorization，只验证直连、cookieless 前缀和末尾斜杠能到达 Go 登录守卫。复跑：`python3 tools/verify_release_routes.py`。
- group9 浏览器门禁校验桥接 Cookie 只匹配签发 Host，不匹配其他端、根域、抽样数字域或签发 Host 的下级域。管理端兜底登录不会把带 `Domain` 的响应 Cookie 改写成 host-only 来通过测试。
- 这不是生产路由配置。共享 Go 仍只校验桥接签名和有效期；RIZ-1339 候选的隔离验证不代表发布。RIZ-1340 仍需在候选配置复核三端登录后的 Host/Cookie 归属和登出；探测入口的拒绝结果不代表共享路由也已拒绝这些路径。

## 三、Go 桥接身份解析

- RIZ-1339 隔离候选：三端签发带会话 ID 与签发端的 host-only `daxin_go_session`。Go 必须通过 `DAXIN_BRIDGE_STATE_FILE` 指向同一套 sim 状态文件（绝对路径、进程可读）；缺失、不可读、解码失败、会话不匹配或已撤销均拒绝桥接，不回退旧格式。JWT 不受影响。登出同时撤销对应会话并清除浏览器桥接 Cookie。
- 候选 Go 的报表和监控接受管理/代理签发，会员注单接口只接受会员签发。管理端只有通过操作员认证才签 `member_id=0`；普通账户进入仿真页面不授予 Go 总控身份。Go 先按 id 查，查不到按账号名兜底。旧 Cookie 必须重新登录；候选 sim 与 Go 需成组启用，不单独替换共享服务。
- 候选每次桥接校验读取 sim 最新文件快照，不缓存成功校验；这不是多机共享会话库。单独还原 sim 状态文件、并行状态写入及快照读取成本应在发布前验证。
- QA 账号在 sim 和 Go 库的 ID 不同但**账号名一致**，所以报表身份解析正常。
- 直连隔离环境（纯 sim）时这个 cookie 存在但没有 Go 可路由，无实际效果。

## 四、对外访问注意

- 公网访问主环境走 `*.hq888888.cc` 域名（Cloudflare 在前面）；团队浏览器访问没问题。
- **脚本/工具验证必须用 `127.0.0.1`+Host 头或直连端口**——Cloudflare 对非浏览器 UA 直接 403 `error code: 1010`。
- 隔离环境端口（181xx-183xx）已监听 `0.0.0.0`，团队可用 `http://34.85.24.102:<port>` 直连。
