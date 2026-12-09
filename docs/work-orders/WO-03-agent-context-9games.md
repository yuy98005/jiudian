# WO-03 代理端 9 游戏上下文路由验证

## 角色
你是大信代理端本地仿真验收员。只做本地浏览器验证和证据固化。

## 工作目录
`/opt/workspaces/other-project`

## 目标
按真实用户路径验证 9 个游戏的代理上下文路由：账户修改、退水设定、注单明细 dialog。

## 必读
- `PROJECT-NOTES.md`
- `.devin/skills/daxin-accounts/SKILL.md`
- `tools/verify_game_pages_runtime.py`
- `daxin-agent/capture/static/game/Scripts/Account/account_returnwater.js`
- `daxin-agent/capture/static/game/Scripts/Monitor/monitor.js`
- `capture-evidence/local-verification/agent-account-context/`
- `capture-evidence/local-verification/agent-monitor-context/`

## 允许修改
只允许新增：
- `tools/verify_agent_context_routes.py`
- `capture-evidence/local-verification/context-agent-<gid>/result.json`
- `capture-evidence/local-verification/context-agent-<gid>/*.png`

不要修改共享 sim/server/mock、verification-status、alignment inventory、PROJECT-NOTES。

## 环境
- 代理端本地：`http://127.0.0.1:18083`
- 本地 mock 登录账号密码均为 `x`
- 不要重启端口；端口不可用就报告停止。

## 关键路径
- 账户：外层“账户管理” → `account.list` → 第一行“修改” → `account.account_basic` → 点击“退水设定” → `account.account_returnwater`
- 注单：外层“即时注单” → 点击注额/盈亏 → 注单明细 dialog
- 代理 shell 初始 `ifr_main` 是隐藏的，必须先点外层菜单，不能直接在隐藏 iframe 操作。

## 任务
对每个游戏 `2001/2002/2003/2102/2103/2202/2203/2300/2301`：
1. 账户修改/退水：验证页面渲染、无 Template Error、无 pageerror、无本地坏响应，记录截图和关键字段。
2. 注单明细：点击真实注额入口，确认 dialog 渲染、分页、行字段，记录截图。
3. 若某游戏无账户行/无注单行，记录 `skipped_with_reason`，不要伪造点击。
4. 输出 9 游戏汇总表。

## 验收
- 必须从真实用户路径进入，不能只改 hash。
- 不把 `{Template Error}` 隐藏掉；有错误必须记录。
- 证据齐全、路径可复现。

## 边界
- 只访问 127.0.0.1。
- 不登录真实站。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
