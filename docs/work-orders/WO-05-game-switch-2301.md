# WO-05 多游戏切换与 2301 下拉展开验证

## 角色
你是大信本地 shell 交互验收员。

## 工作目录
`/opt/workspaces/other-project`

## 目标
验证会员端/代理端 9 个游戏真实切换，特别补上 2301 在“更多游戏”下拉中的展开点击。

## 必读
- `PROJECT-NOTES.md`
- `tools/verify_game_pages_runtime.py`
- `docs/daxin-map/alignment-inventory.json`
- 现有 `game-switch-verification.json`（如有）

## 允许修改
只允许新增：
- `tools/verify_game_switch.py`
- `capture-evidence/local-verification/game-switch/result.json`
- `capture-evidence/local-verification/game-switch/*.png`

不要修改共享 sim/server/mock、verification-status、alignment inventory、PROJECT-NOTES。

## 环境
- 会员端 `http://127.0.0.1:18084`
- 代理端 `http://127.0.0.1:18083`
- 本地 mock 账号密码均为 `x`
- 不要重启端口。

## 任务
1. 登录会员/代理本地 shell。
2. 依次点击 9 个游戏；2301 必须先展开“更多游戏”下拉再点。
3. 每次记录：
   - 点击元素文本
   - iframe URL 是否包含正确 `GameId`
   - iframe `Global.GameId` / `Global.GameType`
   - iframe 文本长度
   - pageerror/console error/本地 4xx/5xx
   - 截图
4. 输出会员/代理各 9 条结果和汇总。

## 验收
- 2301 必须通过真实下拉点击进入，不能直接改 URL 冒充。
- 9/9 有明确结果；失败写原因。
- 不把外网噪音当本地错误。

## 边界
- 只访问 127.0.0.1。
- 不登录真实站。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
