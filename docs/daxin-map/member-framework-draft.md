# 会员端框架结构草案（待真实取证完成后定稿）

## 已确认入口链路

来源：`daxin-member/capture/grab3/static/entry/Scripts/TestSpeedAI.js`

- 统一入口：`https://hhg5589.net/`
- 测速后 PC 会员登录：`https://{host}/Member/Login?Token={token}&device=0`
- 测速后 H5 手机版会员登录：`https://{host}/H5/Member/Login?Token={token}&device=1`
- 会员线路 host 来自测速页 `urls["0"]`
- 代理线路 host 来自测速页 `urls["1"]`

## 会员 PC shell 已确认结构

来源：`daxin-member/webroot/_pages/index.html` 与真实 shell `Scripts/module.js`

- 顶部 header 模块：`use="Common/header"`
- 开奖状态 iframe：`#ifr_result`，初始 `/g/App/Status`
- 主内容 iframe：`#ifr_main`，初始 `/Company/RedirectToGame/?GameId=2001&p=2`
- 顶部导航：
  - 首页
  - 下注状况 `#!betdetail`
  - 账户历史 `#!history`
  - 开奖结果 `#!result`
  - 个人资讯 `#!info`
  - 修改密码 `#!password`
  - 游戏规则 `#!rule`
  - 网络测速 `.fn-netspeed`
- 游戏条：`#lottery_list .item[domain]`，点击后切换 `#ifr_main.src`
- 更多游戏：`#lottery_list .more .item[domain]`
- 游戏显示排序弹窗：`.fn-game-sort`

## 重要行为事实

来源：shell `Common/header` JS

- `pageready` 后 shell 会把 `ifr_result` 切到游戏 `App/GetLatestDrawResult`。
- 切换游戏时会把当前 shell hash 拼接到新游戏 URL 后。
- 公告轮询：`/Notice/GetLatestNotices`、`/Notice/GetUpdateData`。
- 网络测速不是跳转页，是 shell 内动态 iframe 弹层 `/Htmls/net-test.html`。
- 退出确认后调用 `/Member/Logout`。

## 待真实取证补齐

- 每个 hash 模块真实模板/XHR 序列。
- 9 个游戏各自 `G.map` 是否完全一致。
- 各游戏类型皮肤/图片资源真实 hash。
- H5 主框架、路由、资源结构。
