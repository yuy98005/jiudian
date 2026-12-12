# 会员 H5 行为分类（真实证据版）

## 外层 shell 行为

- 游戏切换：`Vue.instance.change_game(game)`
- 布局切换：`Layout_1` / `Layout_2`
- 菜单打开/关闭：`show_menu`
- 游戏列表打开/关闭：`show_gamelist`
- 网络测速：`show_netspeed`
- 退出：确认后 `/Member/Logout`
- 保活/测速：`/Url/NetTestGet`

## 网络测速按需加载（RIZ-1330，仅隔离仿真）

- `cc5949e` 将测速 iframe 的地址交给 Vue 按需绑定，测速页改用同源 jQuery，不探测站外参考站点。用本地存档在临时目录构建两次，生成的 H5 外壳均与该提交逐字节一致。
- 测试员 3 与前端 3 的独立 Chromium 复验均为 **4/4**：两套布局均覆盖 `360×640` 的 2001，以及 `430×932` 的跨族切换（分别到 2102、2202）。冷登录及点击前没有测速请求；打开后只加载一次同源文档并持续探测；关闭后两轮探测间隔内无新增请求，仍返回原游戏。两轮无站外、下注或改密请求。
- 证据位于 `capture-evidence/local-verification/` 下的 `member-h5-1330-qa/cc5949e-speed-tester3/result.json` 和 `member-h5-1330-frontend/cc5949e-speed-frontend3-retest/result.json`，均附开关面板截图。本项不证明此前 `430×932` 首进偶发超时的根因已修复。

## 2001 窄屏模块验收（RIZ-1295，仅隔离仿真）

- `360×640` Chromium 触屏矩阵由测试员 3 和前端 3 独立复跑，均为 **18/18**；每套布局及两个协议分支各用一次性仿真，避免共享已保存的快选状态。
- 两套布局均解码同源号码图（20×209）、实际触控滚动规则页 285 px、保存 ID `75` 并重新进入确认选中、返回游戏。两面长龙在 `Layout_1` 可进入、在 `Layout_2` 隐藏。协议拒绝回到同源入口且不发送接受请求；同意发送一次接受请求并进入 2001。
- 原始证据在 `capture-evidence/local-verification/member-h5-1295/` 下的 `narrow-matrix-4bdf051-tester3/result.json` 和 `narrow-matrix-4bdf051-frontend3-handoff-retest/result.json`，各含分项 JSON 和截图。两轮站外、下注和改密请求均为 0。
- RIZ-1298 可将本矩阵计入「本地通过」；不计为原站成对通过或真机软键盘验收。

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
