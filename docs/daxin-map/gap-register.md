# 大信三端真实缺口分级表

生成：`tools/build_gap_register.py`

## 总览

- 总路由：549
- `runtime_smoke_visual_pending`：174
- `schema_no_real_success`：123
- `context_verified_visual_pending`：90
- `upstream_expected`：83
- `non_page_route`：71
- `closed`：5
- `not_in_shell_map`：2
- `skipped_no_context`：1

## 独立标志（可叠加）

- `visual_missing`：543
- `browser_not_business_validated`：380
- `real_api_missing`：303
- `real_template_missing`：289
- `schema_no_real_success`：232
- `context_verified`：163
- `write_flow_unverified`：139
- `write_flow_local_verified`：61

## 写操作

- 写操作页面总数：200
- 本地已闭环：61
- 权限边界已验证：0
- 待闭环写操作页面：139
- 说明：写操作页面必须做保存/失败/权限/状态刷新闭环；local_verified 只表示本地仿真闭环，不能冒充真实站写成功证据
- 登记：`docs/daxin-map/write-flow-verification.json`

## 优先队列（前 120 条）

| 优先级 | ID | 页面 | schema 证据 | 浏览器 | 视觉 |
|---|---|---|---|---|---|
| `schema_no_real_success` | `agent-2001-monitor.detail` | 注单详情 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.basic` | 基本设置 | 仅真实业务错误 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.betlimit` | 限红设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.odds` | 赔率设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.oddsdrop` | 降赔设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.oddsreduce` | 赔率降低 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2001-setting.other` | 其他设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-account.account_returnwater` | 账户退水 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-monitor.detail` | 注单详情 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-setting.betlimit` | 限红设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-setting.odds` | 赔率设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-setting.oddsdrop` | 降赔设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-setting.oddsreduce` | 赔率降低 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-setting.other` | 其他设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-stat.detail` | 盈亏明细 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2002-stat.stat` | 盈亏统计 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2003-account.account_basic` | 账户基本设置 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2003-account.account_returnwater` | 账户退水 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2003-account.list` | 账户列表 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-info` | 个人资讯 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-monitor.betlist` | 实时注单列表 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2003-monitor.detail` | 注单详情 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2003-result` | 开奖结果 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2003-securityInfo` | 安全设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-setting.betlimit` | 限红设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-setting.odds` | 赔率设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-setting.oddsdrop` | 降赔设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-setting.oddsreduce` | 赔率降低 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-setting.other` | 其他设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-stat.detail` | 盈亏明细 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2003-stat.stat` | 盈亏统计 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2102-account.account_returnwater` | 账户退水 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-monitor.detail` | 注单详情 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-setting.betlimit` | 限红设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-setting.odds` | 赔率设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-setting.oddsdrop` | 降赔设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-setting.oddsreduce` | 赔率降低 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-setting.other` | 其他设置 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-stat.detail` | 盈亏明细 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2102-stat.stat` | 盈亏统计 | 仅登录失效/锁定噪音 | `runtime_passed` | `game_shot` |
| `schema_no_real_success` | `agent-2103-account.account_basic` | 账户基本设置 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2103-account.account_returnwater` | 账户退水 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2103-account.list` | 账户列表 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-info` | 个人资讯 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-monitor.betlist` | 实时注单列表 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2103-monitor.detail` | 注单详情 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2103-result` | 开奖结果 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2103-securityInfo` | 安全设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-setting.betlimit` | 限红设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-setting.odds` | 赔率设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-setting.oddsdrop` | 降赔设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-setting.oddsreduce` | 赔率降低 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-setting.other` | 其他设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-stat.detail` | 盈亏明细 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2103-stat.stat` | 盈亏统计 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2202-account.account_returnwater` | 账户退水 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2202-monitor.detail` | 注单详情 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2203-account.account_basic` | 账户基本设置 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2203-account.account_returnwater` | 账户退水 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2203-account.list` | 账户列表 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2203-info` | 个人资讯 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2203-monitor.betlist` | 实时注单列表 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2203-monitor.detail` | 注单详情 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2203-result` | 开奖结果 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2203-securityInfo` | 安全设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2203-stat.stat` | 盈亏统计 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2300-account.account_returnwater` | 账户退水 | 仅真实业务错误 | `skipped_with_reason` | `game_shot` |
| `schema_no_real_success` | `agent-2300-monitor.detail` | 注单详情 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `agent-2301-account.account_basic` | 账户基本设置 | 完全无真实响应体证据 | `skipped_with_reason` | `none` |
| `schema_no_real_success` | `agent-2301-account.account_returnwater` | 账户退水 | 完全无真实响应体证据 | `skipped_with_reason` | `none` |
| `schema_no_real_success` | `agent-2301-account.list` | 账户列表 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2301-info` | 个人资讯 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2301-monitor.betlist` | 实时注单列表 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2301-monitor.detail` | 注单详情 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2301-result` | 开奖结果 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-2301-securityInfo` | 安全设置 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-2301-stat.stat` | 盈亏统计 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-followbet.edit` | 编辑跟投 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-followbet.log` | 跟投日志 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-log.log` | 系统日志 | 仅真实业务错误 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-notice.notice` | 公告管理 | 仅真实业务错误 | `passed` | `page_shot` |
| `schema_no_real_success` | `agent-shell-profit_report.contribution` | profit_report.contribution | 仅登录失效/锁定噪音 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-profit_report.detail` | profit_report.detail | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-profit_report.ledger` | profit_report.ledger | 仅登录失效/锁定噪音 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-profit_report.member_summary` | profit_report.member_summary | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.detail` | 报表明细 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.discount` | 退水报表 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.discount_detail` | 退水明细 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.discount_member_summary` | 会员退水汇总 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.ledger` | 总账 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report.member_summary` | 会员汇总 | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report_sell.detail` | report_sell.detail | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-report_sell.ledger` | report_sell.ledger | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-report_sell.list` | report_sell.list | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-subcompany.subcompany` | 分公司 | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-total_report.detail` | total_report.detail | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-total_report.ledger` | total_report.ledger | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-total_report.member_summary` | total_report.member_summary | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.contribution` | trading_backend_report.contribution | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.detail` | trading_backend_report.detail | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.ledger` | trading_backend_report.ledger | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.list` | trading_backend_report.list | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.member_summary` | trading_backend_report.member_summary | 完全无真实响应体证据 | `passed` | `none` |
| `schema_no_real_success` | `agent-shell-trading_backend_report.trading_backend_report` | trading_backend_report.trading_backend_report | 完全无真实响应体证据 | `runtime_passed` | `none` |
| `schema_no_real_success` | `member-2001-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2001-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2001-waybet.position` | 指定位置投注 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2002-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2002-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2003-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2003-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2102-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2102-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2103-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2103-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2202-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2202-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2203-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2203-history.period` | 按期汇总 | 仅真实业务错误 | `passed` | `game_shot` |
| `schema_no_real_success` | `member-2300-history.date` | 按日汇总 | 仅真实业务错误 | `passed` | `game_shot` |
