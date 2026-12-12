# 会员 PC 行为分类（真实证据版）

## 只读导航/查询

- shell 顶部 hash 导航：下注状况、账户历史、开奖结果、个人资讯、游戏规则
- 游戏内投注页切换：只加载模板和 `/Bet/GetBetData`
- 历史查询：`/App/GetHistory`、`/Member/GetBetDateSummary`、`/Member/GetBetPeriodSummary`、`/Member/GetBetDateDetail`
- 开奖结果：`/App/GetDrawResults`
- 个人资讯：`/App/GetPersonalInfo`

## 游戏切换与刷新（RIZ-1337，仅本地观察）

- 隔离仿真从默认 `2001` 切到同族 `2002`、跨族 `2102`，两组的激活项、iframe 游戏 ID 和 iframe URL 的 `GameId` 都随点击切换；外壳始终是 `/App/Index`，没有 `GameId` 参数。
- 刷新顶层页面后，两组上述三个游戏标识都回到 `2001`。证据：`capture-evidence/local-verification/member-pc-1337-local-refresh.json`。
- 已有原站存档只覆盖切换打开，没有随后刷新的成对观测。记录为缺少对照，不判定为缺陷，也不把 H5 的刷新保留规则套到 PC。存档审计：`capture-evidence/local-verification/member-pc-1337-archive-audit.md`。

## 弹窗/前端行为

- 网络测速：shell 内动态 iframe 弹层，不是整页跳转
- 游戏显示设置：`.fn-game-sort` 打开选择显示游戏弹窗
- 退出：先确认，再 `/Member/Logout`
- 在线客服：`window.open` 外部客服链接

## 登录协议分支（RIZ-1293，仅隔离仿真）

- 修复 `9c658b4` 移除了 PC 协议页的站外导航配置，构建时也不会重新生成该配置。
- 「不同意」返回同源 `/member/login`，不请求 `/Member/AcceptAgreement`，不进入游戏外壳。
- 「同意」恰好请求一次 `/Member/AcceptAgreement`（HTTP 200），随后进入同源 `/app/index`，游戏 iframe 加载 `2001`。
- 测试员 3 与前端 3 的独立 Chromium 点击复验结果一致，两条路径均未尝试站外导航或下注。证据在 `capture-evidence/local-verification/member-pc-1293/`：测试员 3 的 `agreement-decline-9c658b4-qa.json`、`agreement-accept-9c658b4-browser-qa.json`，以及前端 3 的 `agreement-{decline,accept}-9c658b4-frontend3-retest.json`（均有同名截图）。
- 本节只覆盖协议分支；游戏排序与显示偏好的回读仍待 RIZ-1321。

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
