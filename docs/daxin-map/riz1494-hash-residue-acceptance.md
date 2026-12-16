# RIZ-1494 切游戏 iframe hash 残留：本地对照与判定

时间：2026-12-16（北京时间）｜岗位：全栈4 · 会员 PC（frontend-3）
冻结提交：`a4bf74b`（干净检出 `.devin/worktrees/frontend-3/RIZ-1494/fix-cross-game-iframe-hash-residue-per-real-contract`）
驱动：`tools/verify_member_pc_iframe_hash_residue_1494.py`
证据：`capture-evidence/local-verification/member-pc-1494-hash-residue.json`

## 一、真实契约（已有归档，不新增真实站访问）

`capture-evidence/real-site-survey-20261216/notes.md:120`：会员 PC 依次切换八款游戏后，
`ifr_main` URL 为 `Company/RedirectToGame/?GameId=<id>&p=2&SessionId=#!rule`，
即上一个模块（游戏规则）的 hash 被带进新游戏 iframe。**真实站本身就有该残留**（URL 级实测）。

## 二、本地复现（隔离回环 sim，只读，下注请求全部拦截）

同一驱动在冻结 `a4bf74b` 上跑三组：

| 场景 | iframe src 属性 | 落地 frame | 落点 |
|---|---|---|---|
| 首页直切 2002（对照） | `RedirectToGame/?GameId=2002&p=1&SessionId=` | `/g/App/Index?GameId=2002#!liangm?link=liangm` | 两面盘，54 个投注项 |
| 首页直切 2102（对照） | `RedirectToGame/?GameId=2102&p=1&SessionId=` | `/g/App/Index?GameId=2102#!zhengh?m=1&statno=0` | 整合，82 个投注项 |
| 先开游戏规则再切 2002 | `RedirectToGame/?GameId=2002&p=1&SessionId=#!rule` | `/g/App/Index?GameId=2002#!rule` | 规则页（重要声明），投注项 0 |
| 先开游戏规则再切 2102 | `RedirectToGame/?GameId=2102&p=1&SessionId=#!rule` | `/g/App/Index?GameId=2102#!rule` | 规则页（重要声明），投注项 0 |

九游戏 × 规则前置（2002/2003/2102/2103/2202/2203/2300/2301/2001）逐一复测：
`SessionId` 尾部**只有 `#!rule`**，无其它模块 hash 串入；每款落地均为本游戏规则页，
规则正文含本游戏标题（2001 尾值为 `(S(mock))#!rule`，因该 tab 的 `sessionid` 属性在
`pageready` 后由外层写入，属同一段 vendor 逻辑，非新增差异）。

与真实契约的差异仅两处环境项：sim 会话前缀 `/(S(mock))`、`p=1`（本地 http，真实站 https 为 `p=2`）；
hash 残留本身与真实站一致。

## 三、判定：不是本地多出来的差异，不改产品

- 产生残留的 `change_lottery`（`this.ifr_main.attr("src", domain + "&p=" + protocol + "&SessionId=" + session_id + this.hash)`）
  与设置 `this.hash` 的 `setRouter` 均在 `daxin-member/webroot/Scripts/Common/header.js` 及打包副本
  `Scripts/module.js`，两者自初始导入 `2e54297` 起未改动，是真实站原厂资源。
- 落地为规则页同样是原厂路由：游戏页 `G.map.rule`（`/g/Scripts/app.js` 等，同为初始导入）在
  `location.hash = #!rule` 时加载规则模块。
- 因此按「真实站也这样」处理：**不加本地补丁**。理由同 RIZ-1327 定论——给本地注入真实站没有的
  行为属于自引入保真污染；本条要修的前提是「本地多出来的」，实测不成立。
- 若要改掉该行为，属产品规则变更（真实站也会变），需另行决策，不在本单静默处理。

## 四、未验与边界

- 真实站只记录了 URL，**未记录新游戏落点**（是否同样停在规则页）。本单落点结论来自
  原厂资源同源推断，不是真实站直观测；如需坐实需另派真实站只读取证步骤。
- 「切游戏后刷新回 2001」属 RIZ-1337 范围，本单只记录未计入结论（本地刷新仍回 2001）。
- 未改产品代码、未改 sim、未访问真实站、未写入 Linear。

## 五、复跑

```bash
cd tools && python3 verify_member_pc_iframe_hash_residue_1494.py
```

脚本自带隔离 state、只监听回环随机端口、拦截 `/Bet/DoBet` 与一切外发；
非隔离环境（设置了 `DAXIN_MEMBER_LOCAL` 等覆盖）会直接拒绝运行。
