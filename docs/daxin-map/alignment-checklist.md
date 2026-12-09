# 会员 / 代理 对齐总清单

来源：真实 capture-evidence + 真实 G.map + 本地运行探测。

## 总览

- **member**：总 206，闭合 3，部分 203，缺失 0；本地模板 151，本地 API 170，真实模板证据 169，真实 API 证据 170
- **agent**：总 343，闭合 3，部分 340，缺失 0；本地模板 329，本地 API 282，真实模板证据 91，真实 API 证据 76

> `✅`=真实/本地/视觉/浏览器均通过；`🟡`=有部分证据但未闭合；`❌`=缺失；`⬜`=未做浏览器验收。

## 一、入口链路

### 会员端

- [x] `首　　页` → `#!index` target=ifr_main 浏览器:passed
- [x] `下注状况` → `#!betdetail` target=ifr_main 浏览器:passed
- [x] `账户历史` → `#!history` target=ifr_main 浏览器:passed
- [x] `开奖结果` → `#!result` target=ifr_main 浏览器:passed
- [x] `个人资讯` → `#!info` target=ifr_main 浏览器:passed
- [x] `修改密码` → `#!password`  浏览器:passed
- [x] `游戏规则` → `#!rule` target=ifr_main 浏览器:passed
- [x] `网络测速` → `fn-netspeed`  浏览器:passed

### 代理端

- [x] `账户管理` → `account.list` target=ifr_main 浏览器:passed
- [x] `即时注单` → `monitor.monitor` target=ifr_main 浏览器:passed
- [x] `盈亏统计` → `stat.stat` target=ifr_main 浏览器:passed
- [x] `调赔记录` → `oddslog.oddslog` target=ifr_main 浏览器:passed
- [x] `报表` → `#!report`  浏览器:passed
- [x] `开奖结果` → `result` target=ifr_main 浏览器:passed
- [x] `系统设置` → `setting.basic` target=ifr_main 浏览器:passed
- [x] `管理员` → `#!operator`  浏览器:passed
- [x] `管理员组` → `#!operator_group`  浏览器:passed
- [x] `个人资讯` → `info` target=ifr_main 浏览器:passed
- [x] `安全设置` → `securityInfo` target=ifr_main 浏览器:passed
- [x] `游戏规则` → `rule` target=ifr_main 浏览器:passed
- [x] `修改密码` → `#!password`  浏览器:passed
- [x] `跟投` → `#!followbet.list`  浏览器:passed
- [x] `网络测速` → `fn-netspeed`  浏览器:passed

## 二、游戏切换

- [x] 会员 9 个游戏入口与 G.map 一一对应（真实点击 9/9）
- [x] 代理 9 个游戏入口与 G.map 一一对应（真实点击 9/9）

## 三、当前明确缺口（优先处理）

> 真实站 404 且本地同字节 934 占位的模板/接口不计为本地缺口，视为上游 404 忠实复刻。

- 无

## 四、功能树逐项对照

### 会员端

#### 游戏 2001

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `1to10` 1~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `1to5` 1~5名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `6to10` 6~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | ✅ |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [x] | `guany` 冠亚军组合 | `/Htmls/Bet/guany.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [x] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | ✅ |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | ✅ |
| [ ] | `waybet.track` 追号 | `-` | `/WayBet/GetTrackDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [x] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |

#### 游戏 2002

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `1to10` 1~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `1to5` 1~5名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `6to10` 6~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `guany` 冠亚军组合 | `/Htmls/Bet/guany.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.track` 追号 | `-` | `/WayBet/GetTrackDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2003

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `1to10` 1~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `1to5` 1~5名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `6to10` 6~10名 | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `guany` 冠亚军组合 | `/Htmls/Bet/guany.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.track` 追号 | `-` | `/WayBet/GetTrackDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2102

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `fifth` fifth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `first` first | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fourth` fourth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `guoguan` guoguan | `/Htmls/Bet/guoguan.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `sebo` sebo | `/Htmls/Bet/sebo.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `second` second | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `third` third | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengh` zhengh | `/Htmls/Bet/zhengh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zongh` zongh | `/Htmls/Bet/zongh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2103

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `fifth` fifth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `first` first | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fourth` fourth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `guoguan` guoguan | `/Htmls/Bet/guoguan.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `sebo` sebo | `/Htmls/Bet/sebo.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `second` second | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `third` third | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengh` zhengh | `/Htmls/Bet/zhengh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zongh` zongh | `/Htmls/Bet/zongh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2202

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `eighth` eighth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fifth` fifth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `first` first | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fourth` fourth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `lianm` lianm | `/Htmls/Bet/lianm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `second` second | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `seventh` seventh | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `sixth` sixth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `third` third | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengm` zhengm | `/Htmls/Bet/zhengm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2203

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `eighth` eighth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fifth` fifth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `first` first | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `fourth` fourth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `liangm` 两面盘 | `/Htmls/Bet/liangm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `lianm` lianm | `/Htmls/Bet/lianm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `second` second | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `seventh` seventh | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `sixth` sixth | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `third` third | `/Htmls/Bet/ball.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.draw` 开某投某 | `-` | `/WayBet/GetDrawDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengm` zhengm | `/Htmls/Bet/zhengm.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2300

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `yuxx` yuxx | `/Htmls/Bet/yuxx.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengh` zhengh | `/Htmls/Bet/zhengh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2301

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `betdetail.betdetail` 下注状况 | `/Htmls/bet-detail.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Bet/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.betprint` 注单打印 | `/Htmls/Bet/betprint.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `history.date` 按日汇总 | `/Htmls/History/date.html` | `/Member/GetBetDateSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.detail` 注单明细 | `/Htmls/History/detail.html` | `/Member/GetBetDateDetail` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `history.history` 账户历史 | `/Htmls/History/history.html` | `/App/GetHistory` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `history.period` 按期汇总 | `/Htmls/History/period.html` | `/Member/GetBetPeriodSummary` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/App/GetPersonalInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/result.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `rule` 游戏规则 | `/App/GetRules` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.add` 添加方式投 | `/Htmls/waybet/add_edit.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `waybet.double` 跟上期两面 | `-` | `/WayBet/GetDoubleDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.dragon` 长龙投注 | `-` | `/WayBet/GetDragonDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.position` 指定位置投注 | `-` | `/WayBet/GetPositionDetail/` | ❌ | ✅ | — | ✅ | 🟡 | — |
| [ ] | `waybet.waybet` 方式投 | `/Htmls/waybet/waybet.html` | `/WayBet/List/` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `yuxx` yuxx | `/Htmls/Bet/yuxx.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `zhengh` zhengh | `/Htmls/Bet/zhengh.html` | `/Bet/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

### 代理端

#### Shell 管理功能

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.add` 添加账户 | `/Htmls/Account/add.html` | `-` | ❌ | ❌ | ❌ | — | — | ✅ |
| [ ] | `account.edit_member` 编辑账户 | `/Htmls/Account/edit.html` | `-` | ❌ | ❌ | ❌ | — | — | ✅ |
| [ ] | `account.parent` 下级账户 | `/Htmls/Account/parent.html` | `/Member/GetLowerMember` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `followbet.add` 添加跟投 | `/Htmls/followbet/add.html` | `-` | ❌ | ❌ | ✅ | — | — | ✅ |
| [ ] | `followbet.edit` 编辑跟投 | `-` | `/FollowBet/GetFollowBetDetail` | ❌ | ❌ | — | ✅ | — | ✅ |
| [ ] | `followbet.list` 跟投列表 | `/Htmls/followbet/list.html` | `/FollowBet/GetFollowBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `followbet.log` 跟投日志 | `/Htmls/followbet/log.html` | `/FollowBet/GetFollowBetLog` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `lastnews` 最新公告 | `/Htmls/lastnews.html` | `/Notice/GetLatestNotices` | ✅ | ✅ | ✅ | ✅ | — | — |
| [ ] | `log.log` 系统日志 | `/Htmls/SystemLog/notice.html` | `/SystemLog/GetNoticeLogs` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `log.memberlogin` 会员登录日志 | `/Htmls/SystemLog/memberlogin.html` | `/Member/GetLoginLog` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `log.membermanage` 会员管理日志 | `/Htmls/SystemLog/membermanage.html` | `/Member/GetManageLog` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [x] | `notice.notice` 公告管理 | `/Htmls/Notice/list.html` | `/Notice/GetNoticeList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `operator.add` 添加管理员 | `/Htmls/Operator/add.html` | `/Operator/GetOperatorGroupList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `operator.edit` 编辑管理员 | `/Htmls/Operator/edit.html` | `/Operator/GetOperatorData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `operator.log` 管理员登录日志 | `/Htmls/Operator/loginlog.html` | `/Operator/GetLoginLog` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `operator.operator` 管理员列表 | `/Htmls/Operator/list.html` | `/Operator/GetOperatorList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `operator_group.add` 添加管理员组 | `/Htmls/OperatorGroup/edit.html` | `-` | ❌ | ❌ | ✅ | — | — | ✅ |
| [ ] | `operator_group.edit` 编辑管理员组 | `/Htmls/OperatorGroup/edit.html` | `/Operator/GetOperatorGroupData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `operator_group.operator_group` 管理员组 | `/Htmls/OperatorGroup/list.html` | `/Operator/GetOperatorGroupList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `password` 修改密码 | `/Htmls/password.html` | `-` | ❌ | ❌ | ✅ | — | — | ✅ |
| [ ] | `profit_report.contribution` profit_report.contribution | `/Htmls/ProfitReport/contribution.html` | `/Report/GetContributionSummery` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `profit_report.detail` profit_report.detail | `/Htmls/ProfitReport/detail.html` | `/ProfitReport/GetReportBetDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `profit_report.larger` profit_report.larger | `/Htmls/ProfitReport/Ledger/list-larger.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `profit_report.ledger` profit_report.ledger | `/Htmls/ProfitReport/Ledger/list.html` | `/ProfitReport/GetLedgerSummary` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `profit_report.list` profit_report.list | `/Htmls/ProfitReport/list.html` | `/ProfitReport/GetReportSummary` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `profit_report.member_summary` profit_report.member_summary | `/Htmls/ProfitReport/member-summary.html` | `/ProfitReport/GetReportMemberSummary` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `profit_report.myhold` profit_report.myhold | `/Htmls/ProfitReport/Ledger/list-myhold.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `profit_report.profit_report` profit_report.profit_report | `/Htmls/ProfitReport/report.html` | `/ProfitReport/GetInit` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `report.detail` 报表明细 | `/Htmls/Report/detail.html` | `/Report/GetReportBetDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.discount` 退水报表 | `/Htmls/Report/Discount/list.html` | `/Report/GetReportDiscountSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.discount_detail` 退水明细 | `/Htmls/Report/Discount/detail.html` | `/Report/GetReportDiscountBetDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.discount_member_summary` 会员退水汇总 | `/Htmls/Report/Discount/member-summary.html` | `/Report/GetReportDiscountMemberSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.larger` 大额报表 | `/Htmls/Report/Ledger/list-larger.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `report.ledger` 总账 | `/Htmls/Report/Ledger/list.html` | `/Report/GetLedgerSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.list` 报表汇总 | `/Htmls/Report/list.html` | `/Report/GetReportSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.member_summary` 会员汇总 | `/Htmls/Report/member-summary.html` | `/Report/GetReportMemberSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report.myhold` 我的占成 | `/Htmls/Report/Ledger/list-myhold.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `report.report` 报表首页 | `/Htmls/Report/report.html` | `/Report/GetReportLimitDays` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `report_sell.date` report_sell.date | `/Htmls/ReportSell/date.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `report_sell.detail` report_sell.detail | `/Htmls/ReportSell/detail.html` | `/Report/GetSellReportDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `report_sell.ledger` report_sell.ledger | `/Htmls/ReportSell/Ledger/list.html` | `/Report/GetSellLedgerSummary` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `report_sell.list` report_sell.list | `/Htmls/ReportSell/list.html` | `/Report/GetSellReportSummary` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `report_sell.report_sell` report_sell.report_sell | `/Htmls/ReportSell/report.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `savedraw_log` 开奖日志 | `/Htmls/SaveDrawLog/list.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `subcompany.subcompany` 分公司 | `/Htmls/SubCompany/list.html` | `/SubCompany/GetSubCompanyList` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `total_report.detail` total_report.detail | `/Htmls/TotalReport/detail.html` | `/Report/GetReportBetDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `total_report.larger` total_report.larger | `/Htmls/TotalReport/Ledger/list-larger.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `total_report.ledger` total_report.ledger | `/Htmls/TotalReport/Ledger/list.html` | `/Report/GetLedgerSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `total_report.list` total_report.list | `/Htmls/TotalReport/list.html` | `/Report/GetReportSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `total_report.member_summary` total_report.member_summary | `/Htmls/TotalReport/member-summary.html` | `/Report/GetReportMemberSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `total_report.myhold` total_report.myhold | `/Htmls/TotalReport/Ledger/list-myhold.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `total_report.total_report` total_report.total_report | `/Htmls/TotalReport/report.html` | `/Report/GetReportLimitDays` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `trading_backend_report.contribution` trading_backend_report.contribution | `/Htmls/TradingBackendReport/contribution.html` | `/TradingBackendReport/GetContributionSummery` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `trading_backend_report.detail` trading_backend_report.detail | `/Htmls/TradingBackendReport/detail.html` | `/TradingBackendReport/GetReportBetDetail` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `trading_backend_report.larger` trading_backend_report.larger | `/Htmls/TradingBackendReport/Ledger/list-larger.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `trading_backend_report.ledger` trading_backend_report.ledger | `/Htmls/TradingBackendReport/Ledger/list.html` | `/TradingBackendReport/GetLedgerReport` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `trading_backend_report.list` trading_backend_report.list | `/Htmls/TradingBackendReport/list.html` | `/TradingBackendReport/GetReportSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `trading_backend_report.member_summary` trading_backend_report.member_summary | `/Htmls/TradingBackendReport/member-summary.html` | `/TradingBackendReport/GetReportMemberSummary` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `trading_backend_report.myhold` trading_backend_report.myhold | `/Htmls/TradingBackendReport/Ledger/list-myhold.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `trading_backend_report.trading_backend_report` trading_backend_report.trading_backend_report | `/Htmls/TradingBackendReport/report.html` | `/TradingBackendReport/GetInit/` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |

#### 游戏 2001

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [x] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.1to5` 即时注单-1~5名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `monitor.6to10` 即时注单-6~10名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.liangm` 即时注单-两面盘 | `/Htmls/Monitor/liangm.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [x] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ✅ | ❌ | ✅ | 🟡 | 🟡 | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(nhxku5tkxvyamszt3zorsfwr))/App/Rule` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2002

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `monitor.1to5` 即时注单-1~5名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.6to10` 即时注单-6~10名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.liangm` 即时注单-两面盘 | `/Htmls/Monitor/liangm.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ✅ | ❌ | ✅ | 🟡 | 🟡 | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(gwlijpxmmchheinongcnfcdf))/App/Rule` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2003

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | — | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `monitor.1to5` 即时注单-1~5名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.6to10` 即时注单-6~10名 | `/Htmls/Monitor/ball.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.liangm` 即时注单-两面盘 | `/Htmls/Monitor/liangm.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | — | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(znqpbdogqbdm24fsoi4u0c5g))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |

#### 游戏 2102

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ✅ | ✅ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.zongh` monitor.zongh | `/Htmls/Monitor/zongh.html` | `/Monitor/GetPageInit` | ✅ | ✅ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ✅ | ❌ | ✅ | 🟡 | 🟡 | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(jnoowelaagnwezyasnksvpbi))/App/Rule` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ✅ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ✅ | ✅ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2103

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | — | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.zongh` monitor.zongh | `/Htmls/Monitor/zongh.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ❌ | ✅ | — | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | — | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(olgv2f3ow4gtokcypmpttnrm))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |

#### 游戏 2202

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.eighth` monitor.eighth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.fifth` monitor.fifth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.first` monitor.first | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.fourth` monitor.fourth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.liangm` 即时注单-两面盘 | `/Htmls/Monitor/liangm.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.other` monitor.other | `/Htmls/Monitor/other.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.second` monitor.second | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.seventh` monitor.seventh | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sixth` monitor.sixth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.third` monitor.third | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | 🟡 | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(ofhkoqqnjiwmik2clkdnw21c))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2203

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | — | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.eighth` monitor.eighth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.fifth` monitor.fifth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.first` monitor.first | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.fourth` monitor.fourth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.liangm` 即时注单-两面盘 | `/Htmls/Monitor/liangm.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.other` monitor.other | `/Htmls/Monitor/other.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.second` monitor.second | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.seventh` monitor.seventh | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.sixth` monitor.sixth | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.third` monitor.third | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | — | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(h5igrxismpc1ivmzipl4jymb))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |

#### 游戏 2300

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | 🟡 | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | 🟡 | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | 🟡 | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(yu0imurdishwlxyhmy20negn))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | 🟡 | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ✅ | ✅ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | 🟡 | ✅ |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | 🟡 | 🟡 |

#### 游戏 2301

| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |
|---|---|---|---|---|---|---|---|---|---|
| [ ] | `account.account_basic` 账户基本设置 | `/Htmls/Account/account_basic.html` | `/Member/GetMemberSetting` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `account.account_returnwater` 账户退水 | `/Htmls/Account/account_returnwater.html` | `/Member/GetMemberQuickLimitWater` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `account.list` 账户列表 | `/Htmls/Account/list.html` | `/Member/GetMemberList` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `betpackagelist` 套投注单 | `/Htmls/Report/betpackagelist.html` | `/App/GetPackageBets` | ❌ | ❌ | ❌ | ✅ | — | ✅ |
| [ ] | `info` 个人资讯 | `/Htmls/info.html` | `/Member/GetPersonalSettingInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `monitor.betlist` 实时注单列表 | `/Htmls/Monitor/betlist.html` | `/Monitor/GetRealBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.companysellbet` 公司占成 | `/Htmls/Monitor/company-sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.detail` 注单详情 | `/Htmls/Monitor/betdetail.html` | `/Monitor/GetBetList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.monitor` 即时注单-冠亚和 | `/Htmls/Monitor/monitor.html` | `/Monitor/GetPageInit` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `monitor.sellbet` 卖注 | `/Htmls/Monitor/sell.html` | `/Monitor/GetSellOddsAndWater` | ❌ | ❌ | ✅ | ✅ | — | — |
| [ ] | `monitor.tiaopei` 调赔 | `/Htmls/Monitor/tiaopei.html` | `/Monitor/GetQuickOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `oddslog.dialog_oddslog` 调赔弹窗 | `/Htmls/OddsLog/dialog.oddslog.html` | `/SystemLog/GetOddsChangeMarquee?isLatest=0` | ❌ | ❌ | ✅ | 🟡 | — | ✅ |
| [ ] | `oddslog.oddslog` 调赔记录 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `result` 开奖结果 | `/Htmls/DrawResult/result.html` | `/DrawResult/GetResultList` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `rule` 游戏规则 | `/(S(3hovwmyd2uihe3y2dsfaexsb))/App/Rule` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `securityInfo` 安全设置 | `/Htmls/SecurityInfo/securityinfo.html` | `/Member/GetMemberSecurityInfo` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
| [ ] | `setting.basic` 基本设置 | `/Htmls/Setting/basic.html` | `/SettingBasic/GetBasicSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.betlimit` 限红设置 | `/Htmls/Setting/betlimit.html` | `/SettingBetLimit/GetSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.blank` 空白设置页 | `/Htmls/Setting/blank.html` | `-` | ❌ | ❌ | ✅ | — | — | — |
| [ ] | `setting.odds` 赔率设置 | `/Htmls/Setting/odds.html` | `/SettingOddsWater/GetSettingOdds` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddsdrop` 降赔设置 | `/Htmls/Setting/oddsdrop.html` | `/SettingOddsReduce/GetSettingOddsAutoReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddslog` 赔率日志 | `/Htmls/OddsLog/oddslog.html` | `-` | ❌ | ❌ | ✅ | — | — | 🟡 |
| [ ] | `setting.oddsreduce` 赔率降低 | `/Htmls/Setting/oddsreduce.html` | `/SettingOddsReduce/GetSettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.oddsreduce2` 分公司降赔 | `/Htmls/Setting/oddsreduce2.html` | `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.other` 其他设置 | `/Htmls/Setting/other.html` | `/SettingExtra/GetExtraSetting` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `setting.sell` 卖注设置 | `/Htmls/Setting/sell.html` | `/SettingSell/GetSettingSellData` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.detail` 盈亏明细 | `/Htmls/Stat/detail.html` | `/Stat/SellDetailInitial` | ❌ | ❌ | ✅ | ✅ | — | ✅ |
| [ ] | `stat.stat` 盈亏统计 | `/Htmls/Stat/stat.html` | `/Stat/GetBetData` | ❌ | ❌ | ✅ | ✅ | — | 🟡 |
