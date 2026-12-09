# 会员 PC 行为分类（真实证据版）

## 只读导航/查询

- shell 顶部 hash 导航：下注状况、账户历史、开奖结果、个人资讯、游戏规则
- 游戏内投注页切换：只加载模板和 `/Bet/GetBetData`
- 历史查询：`/App/GetHistory`、`/Member/GetBetDateSummary`、`/Member/GetBetPeriodSummary`、`/Member/GetBetDateDetail`
- 开奖结果：`/App/GetDrawResults`
- 个人资讯：`/App/GetPersonalInfo`

## 弹窗/前端行为

- 网络测速：shell 内动态 iframe 弹层，不是整页跳转
- 游戏显示设置：`.fn-game-sort` 打开选择显示游戏弹窗
- 退出：先确认，再 `/Member/Logout`
- 在线客服：`window.open` 外部客服链接

## 写操作（本地仿真要谨慎复刻；真实站未主动测试提交）

- `/Games/SetMemberGameSort`
- `/Games/UnMemberGameSort`
- `/Member/AddMemberBindingIps`
- `/Member/DeleteMemberBindingIp`
- `/Member/ChangePassword`
- `/Member/SetCustomAccount`
- `/Member/BindGaOtpCode`
- `/Member/DoGaOtpLogin`
- 下注/跟投保存类接口仍需从真实 JS 进一步逐项提取，本次取证器只导航，不提交。

## 真实站现有异常

- 9 个游戏真实域的 `/Htmls/Bet/betpackagelist.html` 均 404
- 9 个游戏真实域的 `/Htmls/Bet/betprint.html` 均 404

## 映射使用注意

- 赛车/时时彩/快乐彩/快三模块 key 不同，不能共用一套 `G.map`。
- 即便模板同名，也必须按游戏 host 与 query 参数区分证据。
- `/Bet/GetBetData` 是所有投注页共用接口，必须靠 `Link` 和 `MarketTypeIds` 判断具体玩法。
