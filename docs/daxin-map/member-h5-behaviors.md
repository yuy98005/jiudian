# 会员 H5 行为分类（真实证据版）

## 外层 shell 行为

- 游戏切换：`Vue.instance.change_game(game)`
- 布局切换：`Layout_1` / `Layout_2`
- 菜单打开/关闭：`show_menu`
- 游戏列表打开/关闭：`show_gamelist`
- 网络测速：`show_netspeed`
- 退出：确认后 `/Member/Logout`
- 保活/测速：`/Url/NetTestGet`

## 内层导航行为

- Vue hash 路由切换，不刷新整页
- `/` 自动重定向 `/bet`
- 投注页 playtype 点击只切换玩法并拉取赔率，不提交订单
- 快选配置、方式投、报表、规则、结果都是独立路由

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
