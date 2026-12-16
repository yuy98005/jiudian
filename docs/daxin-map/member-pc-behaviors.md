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
- 本节只覆盖协议分支。

## 游戏排序与显示偏好（RIZ-1321，仅隔离仿真）

- `/Games/SetMemberGameSort` 和 `/Games/UnMemberGameSort` 按当前已登录会员保存或重置。旧的全局排序无法确认所有者，不用于回读；无偏好时保留默认外壳。
- `/App/Index` 用同一份偏好渲染导航和排序弹层；隐藏游戏仍出现在设置页，超出前八个的可见游戏进入「更多游戏」。设置偏好后，外壳初始载入第一个可见游戏。
- 两个独立会员在同一隔离 sim 中分别保存不同排序，刷新后互不影响；重置一个会员不改变另一个会员。新浏览器上下文重新登录后，两人仍分别回读默认和已保存的偏好。
- 本地登录测速只检测服务端发行的线路，不探测第三方参考站点。前端 3 针对正式交付 `a66a331` 在一次性回环仿真复跑，排序及账号隔离 **10/10**，8 次同源测速探测，站外、下注和改密请求均为 0。修复前网络基线记录了 16 次已拦截的站外请求，不计为排序功能失败。
- 复跑入口：`python3 tools/verify_member_pc_game_sort_readback.py --output-dir <new-evidence-dir>`。证据位于 `capture-evidence/local-verification/member-pc-1293/`：`riz1321-finalize-network-baseline/pc-sort-readback.json`、`riz1321-finalize-backend/pc-sort-readback.json`、`riz1321-a66a331-frontend3-retest/result.json`。RIZ-1298 可计入「本地通过」，不计为原站对照。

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
- 包单/打印没有原生入口：`betprint`、`betpackagelist` 只出现在 `app.js` 路由表，模板无「打印」控件，`printForm` 仅在 JS 引用且模板无该 id；下注状况模板没有连码明细锚点。
- 组合子单只在账户历史逐注明细可用：连码行 `a.fn-view-serial` 打开「玩法明细」弹层并请求 `/App/GetBetChildList`；包注行的 `openPackageDetail` 只有类名，JS 无点击处理（真实存档与本地一致）。2026-12-17 隔离验收见 `capture-evidence/local-verification/frontend-3/RIZ-1548/report.md`；弹层内容与合计仍缺非空子单样本。

## 映射使用注意

- 赛车/时时彩/快乐彩/快三模块 key 不同，不能共用一套 `G.map`。
- 即便模板同名，也必须按游戏 host 与 query 参数区分证据。
- `/Bet/GetBetData` 是所有投注页共用接口，必须靠 `Link` 和 `MarketTypeIds` 判断具体玩法。
