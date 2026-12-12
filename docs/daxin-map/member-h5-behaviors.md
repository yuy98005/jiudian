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

## 快选保存的联调基线（RIZ-1322，仅隔离仿真）

- 正向待修：2001 的设置列表提供 ID `75`，两套布局均原样提交，仿真返回「参数错误」。交付后复验启用、取消和重进回读，不改变盘口快捷栏列表。
- 负向基线：先成功保存 ID `1`，再尝试以未知 ID 替换；两套布局均显示「参数错误」，重进后接口和页面仍保留 ID `1`。修复时应保留此行为。
- 证据位于 `capture-evidence/local-verification/member-h5-1295/`：`quickselect-readback.json`、`quickselect-reject-unknown-atomicity-qa.json` 和对应截图。结果不推断原站写入语义。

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
