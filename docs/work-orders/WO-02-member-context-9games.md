# WO-02 会员端 9 游戏上下文路由验证

## 角色
你是大信会员端本地仿真验收员。只做本地浏览器验证和证据固化。

## 工作目录
`/opt/workspaces/other-project`

## 目标
按真实用户路径验证 9 个游戏的会员上下文路由：`history.date`、`history.detail`、`history.period`。不要裸开 hash 就判失败。

## 必读
- `PROJECT-NOTES.md`
- `.devin/skills/daxin-accounts/SKILL.md`
- `tools/verify_game_pages_runtime.py`
- `tests/test_settlement_history.py`
- `docs/daxin-map/page-runtime-audit-game2001.json`
- `capture-evidence/local-verification/page-audit/member/2001/`

## 允许修改
只允许新增：
- `tools/verify_member_context_routes.py`
- `capture-evidence/local-verification/context-member-<gid>/result.json`
- `capture-evidence/local-verification/context-member-<gid>/*.png`

不要修改共享 sim/server/mock、verification-status、alignment inventory、PROJECT-NOTES。

## 环境
- 会员端本地：`http://127.0.0.1:18084`
- 本地 mock 登录账号密码均为 `x`
- 不要重启端口；如果端口不可用，报告并停止。

## 任务
1. 复用审计器登录流程，按真实 shell 路径进入“账户历史”。
2. 对每个游戏 `2001/2002/2003/2102/2103/2202/2203/2300/2301`：
   - 进入账户历史
   - 依次切换到按日汇总、按期汇总、注单明细
   - 使用真实前端生成的参数/日期上下文，不要凭空构造不存在的成功响应
3. 每个路由记录：URL、hash、textlen、关键文本、template_error、pageerror、console error、本地 4xx/5xx、截图。
4. 输出每个游戏一份 result.json，并在最终回复给出 9 游戏汇总表。

## 验收
- 9 个游戏都尝试过，缺数据必须写明确原因。
- 不把 context_required 裸开错误当失败。
- 不把外网 hinet/baidu 噪音当本地错误。
- 截图和 JSON 证据齐全。

## 边界
- 只访问 127.0.0.1。
- 不登录真实站。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
