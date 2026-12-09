# 会员 H5 手机端框架结构（真实证据版）

证据目录：`capture-evidence/member-h5-deep/`  
深扫结果：9/9 游戏、445 个网络响应、145 个路由/玩法导航事件。  
机器映射：`docs/daxin-map/member-h5-pages.json`。

## 1. 登录/入口链路

真实证据确认：

- H5 登录：`https://{host}/H5/Member/Login?Token={token}&device=1`
- 协议页：`/H5/Member/GetAgreement#/`
- 协议同意后真实跳转：`SESSIONID + "/H5/App/Index"`
- H5 外层首页：`/H5/App/Index#/`

注意：早前误用 PC `/App/Index` 的第一轮 H5 证据已作废，未纳入档案。

## 2. 双层 Vue 结构

H5 不是 PC 的 `G.map` 结构，而是双层 Vue：

### 外层 shell

- 域名：`f{line}.hy9635599andapple.com`
- 路由：
  - `/`
  - `/password`
  - `/game/:link`
- 职责：
  - 游戏列表/游戏分组
  - 切换游戏：`Vue.instance.change_game(game)`
  - 布局切换 `Layout_1/Layout_2`
  - 菜单、测速、退出、密码页
  - 维护 `game_sid`
- 游戏 iframe URL 规则：
  - `SESSIONID + /Company/RedirectToGame/?p={protocol}&SessionId={sid}&device=1&GameId={gameid}#/{module}`

### 内层游戏 H5

- 域名：`{gameid}f{line}.hy9635599andapple.com`
- iframe：`#ifr_main`
- 也是 Vue + vue-router + vant
- `/` 会重定向到 `/bet`

## 3. 内层路由表

赛车/时时彩/快乐彩（2001-2203）为 14 条：

- `/rule` 游戏规则
- `/bet` 投注
- `/info` 个人资讯
- `/waybet` 方式投
- `/waybetmodel/:SettingId/:WayBetId?/:Index?` 方式投模型/编辑
- `/quickselect` 快选配置
- `/weekstat` 两周报表
- `/WeekStatDate` 两周报表日期页
- `/WeekStatDetail` 两周报表明细页
- `/doubledragons` 两面长龙
- `/unsettle` 未结明细
- `/settle` 今日已结
- `/result` 开奖结果
- `*` 回投注

快三（2300/2301）真实路由为 12 条，具体以 `member-h5-pages.json` 为准。

## 4. 各游戏玩法结构

| 游戏 | 玩法 |
|---|---|
| 2001/2002/2003 | 两面盘、1 ~ 10、1 ~ 5、6 ~ 10、冠亚军组合 |
| 2102/2103 | 整合、两面盘、第一球、第二球、第三球、第四球、第五球 |
| 2202/2203 | 两面盘、第一球~第八球、正码、连码 |
| 2300/2301 | 整合、鱼虾蟹 |

## 5. 静态资源结构

外层登录/协议/ shell：

- `/Areas/H5/Scripts/Libs/vant.min.css`
- `/Areas/H5/Styles/login_ai.css`
- `/Areas/H5/Styles/default.css`
- `/Areas/H5/Styles/app.css`
- `/Areas/H5/Scripts/Libs/jquery.js`
- `/Areas/H5/Scripts/Libs/vue.min.js`
- `/Areas/H5/Scripts/Libs/vue-router.min.js`
- `/Areas/H5/Scripts/Libs/vant.min.js`
- `/Areas/H5/Scripts/Secret/{Barrett,BigInt,RSA,Secret}.js`
- `/Areas/H5/Scripts/bundle.js`

内层游戏 H5 也使用 `/Areas/H5/...`，但版本号与外层不同，不能混用。

## 6. 已提取接口清单

内层 bundle 中确认的接口包括：

- 投注：`/Bet/GetBetData`、`/Bet/DoBet`
- 个人/历史：`/App/GetPersonalInfo`、`/App/GetHistory`、`/Member/GetBetDateSummary`、`/Member/GetBetDateDetail`
- 开奖/规则：`/App/GetDrawResults`、`/App/GetRules`
- 快选：`/Member/GetQuickSelectBetOddsData`、`/Member/UpdateMemberQuickSelect`
- 方式投：`/WayBet/List`、各详情接口、Create/Update/Delete/SuspendOrRun
- 其他：`/Member/MemberInfo`、`/Url/NetTestGet`

## 7. 行为事实

- 外层 `change_game(game)` 后更新 `game_url`，iframe 重新加载对应游戏。
- 外层通过 `doc.triggerHandler` 向内层发送 `change_playtype` 等事件。
- `change_layout()` 在 `Layout_1/Layout_2` 间切换并重载 iframe。
- `gameid >= 2400 && gameid < 2600` 会强制布局类 `Layout_2`（当前 9 个英国游戏不命中）。
- 外层 `back_home()` 回 `/` 并隐藏游戏视图。
- 内层 playtype 点击只切换玩法和拉取赔率，不等于提交订单。

## 8. 证据边界

- `member-h5-pages.json` 中的接口归属是按导航时间窗提取的候选证据；轮询接口可能串入，不能把候选关系当作精确静态绑定。
- 精确到组件级的接口绑定需要继续从 bundle 反编译/二次插桩确认。
