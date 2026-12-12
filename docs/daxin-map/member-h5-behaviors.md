# 会员 H5 行为分类（真实证据版）

## 外层 shell 行为

- 游戏切换：`Vue.instance.change_game(game)`
- 布局切换：`Layout_1` / `Layout_2`
- 菜单打开/关闭：`show_menu`
- 游戏列表打开/关闭：`show_gamelist`
- 网络测速：`show_netspeed`
- 退出：确认后 `/Member/Logout`
- 保活/测速：`/Url/NetTestGet`

## 修改密码页的窄屏返回（RIZ-1295，仅隔离仿真）

- `5668eb5` 为 `Layout_2` 的密码表单留出底栏空间。`360×300` 的独立触控复验中，从 `2001`、`2102` 分别进入修改密码页；上滑表单时底栏不移动，点底栏「游戏」后表单关闭、原游戏玩法列表恢复，iframe 仍是原游戏及 `#/bet`。
- 证据：`capture-evidence/local-verification/member-h5-1295-password-return-to-game-300.json` 及同名前缀的四张截图。复跑 `python3 tools/verify_member_h5_password_focus_qa.py --compact-return-300 --output <新证据路径>`，仅使用一次性本地仿真。未提交改密或下注；不替代真机软键盘验收。

## 内层导航行为

- Vue hash 路由切换，不刷新整页
- `/` 自动重定向 `/bet`
- 投注页 playtype 点击只切换玩法并拉取赔率，不提交订单
- 快选配置、方式投、报表、规则、结果都是独立路由

## 快选保存的联调复验（RIZ-1322，仅隔离仿真）

- 修复前：2001 的目录提供 ID `75`，两套布局均正确提交，但被仿真拒绝。有效 ID `1` 可保存，混入未知 ID 时拒绝且不改变原选择。
- 后端 `4bdf051` 改为按当前游戏的设置目录校验。`320×620` 隔离 Chromium 中，两套布局各完成启用、拒绝未知 ID、停用，前端独立复验 **6/6**。每次离开后重进，接口与界面选中态一致；混入未知 ID 时提示「参数错误」，整组选中项不变，仍保留 ID `75`。
- 六组进入 2001 时读取的盘口快捷栏始终为同一组 16 个 ID，不包含 `75`；下注、改密请求均为 0。结果不推断原站写入语义。
- 证据位于 `capture-evidence/local-verification/member-h5-1295/`：修复前 `quickselect-readback.json`、`quickselect-reject-unknown-atomicity-qa.json`；修复后 `riz1322-save-readback-rejection-4bdf051-qa.json`（测试员 3）、`riz1322-4bdf051-frontend3-retest.json`（前端 3），均附截图。

## 写操作接口（只记录，不主动提交）

- `/Bet/DoBet`
- `/Member/UpdateMemberQuickSelect`
- `/WayBet/Create*`
- `/WayBet/Update*`
- `/WayBet/Delete`
- `/WayBet/SuspendOrRun`

## 只读/查询接口

- `/Bet/GetBetData`
- `/App/GetPersonalInfo`
- `/App/GetHistory`
- `/Member/GetBetDateSummary`
- `/Member/GetBetDateDetail`
- `/App/GetDrawResults`
- `/App/GetRules`
- `/Member/GetQuickSelectBetOddsData`
- `/WayBet/List` 与 detail 类接口

## 深扫已覆盖

- 9/9 游戏切换
- 赛车 5 个玩法 × 3 游戏
- 时时彩 7 个玩法 × 2 游戏
- 快乐彩 11 个玩法 × 2 游戏
- 快三 2 个玩法 × 2 游戏
- 每游戏 10 个主要无参数路由
