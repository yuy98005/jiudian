# RIZ-1287 管理端运营外壳补证

离线复核 2026-12-11 的真实管理端 H1 归档，与此前 group1 的 27 步点击证据配对。本轮没有登录真实站、没有重新运行仿真，也没有修改业务数据。

| 模块 | 新归档：真实管理端 | 已有 group1 点击证据 | 判断 |
| --- | --- | --- | --- |
| 公告设定 | `GET /Notice/GetNoticeList` HTTP 200，业务 `Status=1`，第一页共 9 条 | 同入口 `Status=2`，提示无操作权限 | 真实有数据与本地权限拒绝不是同一状态，归 RIZ-1299 接口/身份样本 |
| 系统日志 | `GET /SystemLog/GetNoticeLogs` HTTP 200，业务 `Status=1`，`RecordCount=0` | 同入口 `Status=2`，提示无操作权限 | 真实成功空态不能用本地拒绝替代，归 RIZ-1299 |
| 跟投 | `GET /FollowBet/GetFollowBetList` HTTP 200，业务 `Status=1`，`Details=[]` | 打开、手动刷新均为 `Status=1`、`Details=[]` | 列表空态可配对；本地刷新已取证，真实归档未做刷新或详情 |

归档 `capture-evidence/admin-visual-real-h1-20261211/`：`result.json` 的 `notice`、`log-system`、`followbet-list` 三个场景；`shots/` 下同名截图均为 1500×950；`index.jsonl` 中三个 GET 对应的响应体校验过 SHA-256。归档仅证明一次菜单点击和后续各路由渲染，不证明三条导航分别从菜单逐项点击；已记录的 XHR/fetch POST 仅为登出。原归档包含会话相关 URL，不在报告中复制。

本地证据：`capture-evidence/local-verification/admin-2001-operations/result.json` 及同目录 `api/`。RIZ-1287 仍缺真实一级代理关键词与第二页样本、管理员停用/关键词/登入纪录及返回样本，也仍缺可验证受限角色的本地 fixture。

这批归档不含 2001 游戏 iframe 的开奖与日历截图，也没有即时注单开收盘状态、游戏盈亏/操盘筛选交互证据，不用于关闭 RIZ-1278、RIZ-1288 或 RIZ-1307。

## 公告日志：成功空态与原生权限拒绝

测试员1在 group1 用两个独立浏览器上下文从顶部实点「系统日志」，复核前端交付 `78d85c1`、`49e51cd`。两次均用原生本地登录，无测试垫片。

| 来源 | `/SystemLog/GetNoticeLogs` | 界面反馈 |
| --- | --- | --- |
| group1 原生响应，不替换日志接口 | HTTP 200，`Status=2` | 显示「没有操作权限」，不显示成功空表 |
| 浏览器内回放已有空结果夹具，不改 sim | HTTP 200，`Status=1`、0 条 | 六列表头与「暂无数据」可见，无权限弹窗；改日期到 2026-12-11 后请求 `Date=2026-12-11`、`pageindex=1`，旧行被替换，空态重新渲染 |

两条分支均符合预期，无页面异常或业务写请求。结论仅证明前端能区分两种响应，并确认原生身份/权限差异仍存在；回放不等于后端授权修复，也不能补足非空、受限角色或真实站同状态证据。

复跑：`python3 tools/verify_admin_notice_log_states.py <新证据目录>`。本轮证据：`capture-evidence/local-verification/riz-1287-notice-states-20261211T172609Z/` 中的 `result.json` 及三张仅截表格或提示框的截图。未访问真实站、共享服务或写入 Linear。

## 公告日志：从有数据的第二页切换到空日期

复用前端 `3b2a666` 的 31 条合成日志，只在浏览器中按所选日期回放，不写入 sim。点击进入空表后，从日历选择 `2026-12-11` 并查询；第 1 页请求返回 30 行，点击下一页得到第 2 页唯一的 `qa-log-31`。停留在第 2 页时切换到 `2026-12-10` 再查询：请求携带新日期和 `pageindex=1`，成功返回 0 条，界面只显示「暂无数据」，旧日志行和第 2 页指示均消失。四个日志请求均为 GET、HTTP 200、`Status=1`；无业务写请求或页面异常。

复跑：`python3 tools/verify_admin_notice_log_states.py --populated-to-empty <新证据目录>`。证据：`capture-evidence/local-verification/riz-1287-notice-transition-20261211T173211Z/` 下的 `result.json` 和两张表格截图。结论只覆盖浏览器换日期、分页重置与清除旧内容；不外推原生权限、真实日志或服务端筛选。

## 公司视角与受限视角：原生隔离 sim 夹具

以下命令用临时 state/bets 文件分别启动两个仅回环的管理端 sim。公司夹具开放公告和公告日志查询；受限夹具用相同的合成记录验证权限拒绝。两者使用各自的合成登录账号，不复用真实账号或共享服务。访问权由**夹具实例**的现有仿真开关决定，不代表同一服务内的真实公司/管理员角色权限，也不验证菜单隐藏。

```bash
unshare --net sh -c 'ip link set lo up && python3 tools/verify_admin_company_notice_fixture.py "capture-evidence/local-verification/riz1287-company-$(date +%Y%m%dT%H%M%S)"'
```

从菜单进入公告与系统日志，核对 31 条公告跨页、31 条同日合成日志跨页、另一天仅一条、从第二页切空日期归到第一页，以及受限视角的权限提示。响应来自原生 sim，不替换浏览器响应。只允许登录所需的请求与读取，结束时核对夹具公告、日志及开关未变，并回收临时实例。不要用 group1 或真实站替代此命令。

本地交付证据：`capture-evidence/local-verification/riz1287-native-company-fixture-run5/result.json` 及同目录五张截图。公司视角九个 GET 返回成功；受限视角两个 GET 均返回 `Status=2`，原生页面显示权限提示。这不补足真实站对照或实际角色可见性的证据。
