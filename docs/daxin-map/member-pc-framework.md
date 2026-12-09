# 会员 PC 端框架结构（真实证据版）

证据目录：`capture-evidence/member-pc/`  
证据规模：1402 个网络响应、332 个 DOM 页面快照、35 个结构映射、20 张截图。  
页面映射：`docs/daxin-map/member-pc-pages.json`（206/206 条均有真实证据）。

## 1. 入口链路

来源：真实入口/测速响应与 `TestSpeedAI.js`。

- 统一入口：`https://hhg5589.net/`
- 安全码 POST 到 `/App/TestSpeed`
- PC 登录：`https://{host}/Member/Login?Token={token}&device=0`
- H5 登录：`https://{host}/H5/Member/Login?Token={token}&device=1`
- 会员线路 host：测速页 `urls["0"]`
- 代理线路 host：测速页 `urls["1"]`

## 2. PC shell 框架

来源：真实 shell DOM、iframe 快照、`Common/header` JS。

- 顶部 header 模块：`use="Common/header"`
- 开奖状态 iframe：`#ifr_result`
- 主内容 iframe：`#ifr_main`
- 游戏内还会打开 `/Htmls/domain.html` 子 iframe。
- 网络测速不是独立跳转页，而是 shell 内动态 iframe 弹层 `/Htmls/net-test.html`。

顶部导航：

| 显示 | 路由/行为 |
|---|---|
| 首页 | `name=index`，恢复游戏初始 hash |
| 下注状况 | `#!betdetail` |
| 账户历史 | `#!history` |
| 开奖结果 | `#!result` |
| 个人资讯 | `#!info` |
| 修改密码 | `#!password` |
| 游戏规则 | `#!rule` |
| 网络测速 | `.fn-netspeed` 弹层 |

## 3. 游戏切换

- 游戏条：`#lottery_list .item[domain]`
- 更多游戏：`#lottery_list .more .item[domain]`
- 点击后 shell 修改 `#ifr_main.src` 到对应 `GameId`。
- 切换游戏会把当前 hash 拼接到新游戏 URL。
- `pageready` 后 `#ifr_result` 切到对应游戏 `App/GetLatestDrawResult`。

## 4. 9 个游戏真实模块结构

| 游戏 | 类型 | 模块数 | 特征模块 |
|---|---:|---:|---|
| 2001/2002/2003 | 赛车类 | 22 | `liangm/1to10/1to5/6to10/guany` |
| 2102/2103 | 时时彩 | 26 | `liangm/first~fifth/zhengh/zongh/guoguan/sebo` |
| 2202/2203 | 快乐彩 | 27 | `liangm/first~eighth/zhengm/lianm` |
| 2300/2301 | 快三 | 17 | `zhengh/yuxx` |

完整 key → 模板/API/参数映射见 `member-pc-pages.json`。

## 5. 通用模块

每个游戏都有以下通用结构（具体 key 以 JSON 为准）：

- `betdetail.betdetail`：下注状况
- `history.history/date/period/detail/betprint`：账户历史
- `result`：开奖结果
- `info`：个人资讯
- `rule`：游戏规则
- `waybet.*`：跟投/追号相关
- `betpackagelist`：注单包列表

## 6. 真实站当前确认的 404

以下模板在 9 个游戏真实域均返回 404，不是本地漏抓：

- `/Htmls/Bet/betpackagelist.html`
- `/Htmls/Bet/betprint.html`

## 7. 轮询/行为事实

来源：真实 JS 与网络响应。

- 公告轮询：`/Notice/GetLatestNotices`、`/Notice/GetUpdateData`
- 开奖轮询：`/App/GetLatestDrawResult?Ajax=1`
- 会员信息轮询：`/Member/MemberInfo`
- 退出确认后调用 `/Member/Logout`
- 绑定 IP 事件： `/Member/AddMemberBindingIps`、`/Member/DeleteMemberBindingIp`
- 谷歌验证弹窗： `/Member/GetGaQrCode`
- 游戏排序保存：`/Games/SetMemberGameSort`；重置：`/Games/UnMemberGameSort`
