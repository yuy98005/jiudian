# 代理全功能矩阵

生成：`tools/build_agent_function_matrix.py`

> shell 与 9 个游戏分别建账；游戏/玩法页面不能互相代表。API、写操作、浏览器和视觉是不同验收维度。新开户必须按真实平台流程设置自定义账号。

## 总览

- 页面项：343（shell 60 + 游戏内 283）
- 写端点：72（本地闭环 19，真实+本地 12，权限边界 16，待闭环 25）

## 游戏 × 页面覆盖

| 游戏 | 类型 | 页面项 | 真实成功 schema | 浏览器业务通过 | 视觉缺口 | 浏览器业务缺口 |
|---|---:|---:|---:|---:|---:|---:|
| 2001 | 1 | 31 | 14 | 11 | 29 | 20 |
| 2002 | 1 | 31 | 12 | 11 | 31 | 20 |
| 2003 | 1 | 31 | 6 | 11 | 31 | 20 |
| 2102 | 2 | 29 | 10 | 9 | 29 | 20 |
| 2103 | 2 | 29 | 4 | 8 | 29 | 21 |
| 2202 | 3 | 38 | 20 | 19 | 38 | 19 |
| 2203 | 3 | 38 | 13 | 18 | 38 | 20 |
| 2300 | 4 | 28 | 10 | 7 | 28 | 21 |
| 2301 | 4 | 28 | 3 | 6 | 28 | 22 |

## Shell 功能（60 项）

| 功能 | 页面 | 主状态 | schema | 浏览器 | 写操作 |
|---|---|---|---|---|---|
| `account.add` | 添加账户 | `upstream_expected` | `not_scanned` | `upstream404_expected` | `-` |
| `account.edit_member` | 编辑账户 | `upstream_expected` | `not_scanned` | `upstream404_expected` | `-` |
| `account.parent` | 下级账户 | `runtime_smoke_visual_pending` | `real_success` | `runtime_passed` | `-` |
| `followbet.add` | 添加跟投 | `context_verified_visual_pending` | `not_scanned` | `passed` | `local_write_flow_verified` |
| `followbet.edit` | 编辑跟投 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `local_write_flow_verified` |
| `followbet.list` | 跟投列表 | `context_verified_visual_pending` | `real_success` | `passed` | `local_write_flow_verified` |
| `followbet.log` | 跟投日志 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `local_write_flow_verified` |
| `lastnews` | 最新公告 | `not_in_shell_map` | `real_success` | `not_in_shell_map` | `-` |
| `log.log` | 系统日志 | `schema_no_real_success` | `real_business_error_only` | `passed` | `-` |
| `log.memberlogin` | 会员登录日志 | `runtime_smoke_visual_pending` | `real_success` | `passed` | `-` |
| `log.membermanage` | 会员管理日志 | `runtime_smoke_visual_pending` | `real_success` | `passed` | `-` |
| `notice.notice` | 公告管理 | `schema_no_real_success` | `real_business_error_only` | `passed` | `local_write_flow_verified` |
| `operator.add` | 添加管理员 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `operator.edit` | 编辑管理员 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `operator.log` | 管理员登录日志 | `context_verified_visual_pending` | `real_success` | `passed` | `local_write_flow_verified` |
| `operator.operator` | 管理员列表 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `operator_group.add` | 添加管理员组 | `context_verified_visual_pending` | `not_scanned` | `passed` | `-` |
| `operator_group.edit` | 编辑管理员组 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `operator_group.operator_group` | 管理员组 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `password` | 修改密码 | `runtime_smoke_visual_pending` | `not_scanned` | `passed` | `-` |
| `profit_report.contribution` | profit_report.contribution | `schema_no_real_success` | `real_auth_noise_only` | `runtime_passed` | `-` |
| `profit_report.detail` | profit_report.detail | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `profit_report.larger` | profit_report.larger | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `profit_report.ledger` | profit_report.ledger | `schema_no_real_success` | `real_auth_noise_only` | `runtime_passed` | `-` |
| `profit_report.list` | profit_report.list | `runtime_smoke_visual_pending` | `mixed_evidence` | `runtime_passed` | `-` |
| `profit_report.member_summary` | profit_report.member_summary | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |
| `profit_report.myhold` | profit_report.myhold | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `profit_report.profit_report` | profit_report.profit_report | `runtime_smoke_visual_pending` | `real_success` | `runtime_passed` | `-` |
| `report.detail` | 报表明细 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.discount` | 退水报表 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.discount_detail` | 退水明细 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.discount_member_summary` | 会员退水汇总 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.larger` | 大额报表 | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `report.ledger` | 总账 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.list` | 报表汇总 | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `report.member_summary` | 会员汇总 | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report.myhold` | 我的占成 | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `report.report` | 报表首页 | `runtime_smoke_visual_pending` | `real_success` | `runtime_passed` | `-` |
| `report_sell.date` | report_sell.date | `runtime_smoke_visual_pending` | `not_scanned` | `runtime_passed` | `-` |
| `report_sell.detail` | report_sell.detail | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `report_sell.ledger` | report_sell.ledger | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |
| `report_sell.list` | report_sell.list | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |
| `report_sell.report_sell` | report_sell.report_sell | `runtime_smoke_visual_pending` | `not_scanned` | `runtime_passed` | `-` |
| `savedraw_log` | 开奖日志 | `not_in_shell_map` | `not_scanned` | `not_in_shell_map` | `-` |
| `subcompany.subcompany` | 分公司 | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |
| `total_report.detail` | total_report.detail | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `total_report.larger` | total_report.larger | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `total_report.ledger` | total_report.ledger | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `total_report.list` | total_report.list | `context_verified_visual_pending` | `real_success` | `passed` | `-` |
| `total_report.member_summary` | total_report.member_summary | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `total_report.myhold` | total_report.myhold | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `total_report.total_report` | total_report.total_report | `runtime_smoke_visual_pending` | `real_success` | `runtime_passed` | `-` |
| `trading_backend_report.contribution` | trading_backend_report.contribution | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `trading_backend_report.detail` | trading_backend_report.detail | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `trading_backend_report.larger` | trading_backend_report.larger | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `trading_backend_report.ledger` | trading_backend_report.ledger | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |
| `trading_backend_report.list` | trading_backend_report.list | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `trading_backend_report.member_summary` | trading_backend_report.member_summary | `schema_no_real_success` | `no_real_api_evidence` | `passed` | `-` |
| `trading_backend_report.myhold` | trading_backend_report.myhold | `non_page_route` | `not_scanned` | `fragment_only` | `-` |
| `trading_backend_report.trading_backend_report` | trading_backend_report.trading_backend_report | `schema_no_real_success` | `no_real_api_evidence` | `runtime_passed` | `-` |

## 待闭环写端点

- `/Member/BindGaOtpCode`
- `/Member/ChangeJointOdds`
- `/Member/Logout`
- `/Member/ResetMemberBindingIp`
- `/Member/ResetMemberBindingOtp`
- `/Monitor/UpdateMultiOdds`
- `/Monitor/UpdateOddsForMultiSubCompany`
- `/Monitor/UpdateQuickOdds`
- `/Monitor/UpdateStatus`
- `/Operator/UpdateOperatorCompanyMapping`
- `/Period/FastClose`
- `/Period/FastOpen`
- `/SettingBasic/UpdateBasicSetting`
- `/SettingBetLimit/UpdateSetting`
- `/SettingExtra/SetSafePassword`
- `/SettingExtra/UpdateExtraSetting`
- `/SettingOddsReduce/UpdateSettingOddsAutoReduce`
- `/SettingOddsReduce/UpdateSettingOddsReduce`
- `/SettingOddsWater/UpdateSettingOdds`
- `/SettingSell/UpdateOneSettingSell`
- `/SettingSell/UpdateSettingSell`
- `/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce`
- `/Stat/CancelCompanyOuterBet`
- `/Stat/ReSetOutgoingData`
- `/Stat/UpdateCompanyOuterBet`

## 使用规则

- 每个游戏、每个玩法页单独验收；同类型资产相同不代表动态数据、业务行为或视觉已验证。
- `real_success` 只表示已有真实成功响应证据，不表示本地所有写操作已取证。
- 真实开户/开代理必须补原始账号、自定义账号、详情回读和登录别名证据。
- 视觉必须真实站与本地同路由、同玩法、同状态配对，不能用游戏打开图代替子页面。
