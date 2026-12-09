# 写端点矩阵

生成：`tools/build_write_endpoint_matrix.py`

> 按真实前端 JS 静态扫描。`local_write_flow_verified` 只表示本地仿真闭环；`real_and_local_write_flow_verified` 表示真实站写成功证据也已取得。动态拼接 URL 可能漏扫。

## 总览

- API 端点总数：227
- 前端写端点总数：96
- 本地已闭环：36
- 真实+本地双验证：12
- 权限边界已验证：3
- 待闭环：45
- `agent`：写端点 72，本地闭环 19，待闭环 38
- `member`：写端点 24，本地闭环 17，待闭环 7

## 待闭环写端点

| 端 | 端点 | 调用模块 |
|---|---|---|
| `agent` | `/Member/AddMemberBindingIps` | - |
| `agent` | `/Member/BindGaOtpCode` | -, BindOTP/add_bindotp |
| `agent` | `/Member/ChangeJointOdds` | - |
| `agent` | `/Member/ChangePassword` | -, Member/password |
| `agent` | `/Member/DeleteMember` | - |
| `agent` | `/Member/DeleteMemberBindingIp` | - |
| `agent` | `/Member/Logout` | - |
| `agent` | `/Member/ResetMemberBindingIp` | - |
| `agent` | `/Member/ResetMemberBindingOtp` | - |
| `agent` | `/Member/ResetSafeCode` | - |
| `agent` | `/Member/SetSafeCode` | -, Common/set_usesafepassword |
| `agent` | `/Member/SkipSafeCode` | -, Common/set_usesafepassword |
| `agent` | `/Monitor/UpdateMultiOdds` | Monitor/tiaopei |
| `agent` | `/Monitor/UpdateOddsForMultiSubCompany` | Monitor/monitor |
| `agent` | `/Monitor/UpdateQuickOdds` | Monitor/tiaopei |
| `agent` | `/Monitor/UpdateStatus` | Monitor/monitor |
| `agent` | `/Operator/DisableOperator` | -, Operator/operator.list |
| `agent` | `/Operator/EnableOperator` | -, Operator/operator.list |
| `agent` | `/Operator/ResetMemberBindingIp` | - |
| `agent` | `/Operator/ResetMemberBindingOtp` | -, Account/submembers |
| `agent` | `/Operator/UnlockOperator` | -, Operator/operator.list |
| `agent` | `/Operator/UpdateOperatorCompanyMapping` | -, Operator/operator.companydata |
| `agent` | `/Operator/UpdateOperatorGroupMapping` | -, Operator/operator.edit |
| `agent` | `/Period/FastClose` | PeriodStatus/view |
| `agent` | `/Period/FastOpen` | PeriodStatus/view |
| `agent` | `/SettingBasic/UpdateBasicSetting` | Setting/basic |
| `agent` | `/SettingBetLimit/UpdateSetting` | Setting/betlimit |
| `agent` | `/SettingExtra/SetSafePassword` | Setting/other |
| `agent` | `/SettingExtra/UpdateExtraSetting` | Setting/other |
| `agent` | `/SettingOddsReduce/UpdateSettingOddsAutoReduce` | Setting/oddsdrop |
| `agent` | `/SettingOddsReduce/UpdateSettingOddsReduce` | Setting/oddsreduce |
| `agent` | `/SettingOddsWater/UpdateSettingOdds` | Setting/odds |
| `agent` | `/SettingSell/UpdateOneSettingSell` | Monitor/monitor |
| `agent` | `/SettingSell/UpdateSettingSell` | Setting/sell |
| `agent` | `/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce` | Setting/oddsreduce2 |
| `agent` | `/Stat/CancelCompanyOuterBet` | Stat/detail |
| `agent` | `/Stat/ReSetOutgoingData` | Stat/detail |
| `agent` | `/Stat/UpdateCompanyOuterBet` | Stat/editsell |
| `member` | `/Games/SetMemberGameSort` | GameSort/gamesort |
| `member` | `/Games/UnMemberGameSort` | GameSort/gamesort |
| `member` | `/Member/BindGaOtpCode` | -, BindOTP/add_bindotp |
| `member` | `/Member/ChangePassword` | -, Member/password |
| `member` | `/Member/Logout` | -, Common/header |
| `member` | `/Member/SetCustomAccount` | -, Member/customAccount |
| `member` | `/Member/SkipOtp` | -, Member/BindOtp |

## 已闭环/权限边界写端点

| 端 | 端点 | 证据 |
|---|---|---|
| `agent` | `/FollowBet/AddFollowBetSetting` | tests/test_agent_followbet_write_flow.py |
| `agent` | `/FollowBet/ChangeStatus` | tests/test_agent_followbet_write_flow.py |
| `agent` | `/FollowBet/DeleteFollowBetSetting` | tests/test_agent_followbet_write_flow.py |
| `agent` | `/FollowBet/UpdateFollowBetSetting` | tests/test_agent_followbet_write_flow.py |
| `agent` | `/Games/SetMemberGameSort` | tests/test_agent_operator_group_and_game_sort.py |
| `agent` | `/Games/UnMemberGameSort` | tests/test_agent_operator_group_and_game_sort.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Member/CreateMember` | capture-evidence/agent2-create-20261208/maps/createmember-taps-parsed.json<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/DisableMember` | capture-evidence/agent2-disable-ops-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/LockMember` | capture-evidence/agent2-lock-success-raw-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/PauseMember` | capture-evidence/agent2-pause-ops-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/ResumeDisabledMember` | capture-evidence/agent2-disable-ops-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/ResumeLockedMember` | capture-evidence/agent2-unlock-restore-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/ResumePausedMember` | capture-evidence/agent2-pause-ops-20261208/maps/write-taps.jsonl<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/SetCustomAccount` | capture-evidence/agent2-first-init-20261208/maps/setcustom-taps-parsed.json<br>tests/test_agent_account_lifecycle.py<br>capture-evidence/local-verification/agent-init-browser/result.json |
| `agent` | `/Member/SkipOtp` | capture-evidence/agent2-first-init-20261208/maps/skipotp-taps.json<br>capture-evidence/local-verification/agent-init-browser/result.json |
| `agent` | `/Member/UnCustomAccount` | capture-evidence/agent-reset-custom-20261208/<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/UpdateActualHoldRate` | tests/test_agent_account_settings_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Member/UpdateHoldMoneyDiscount` | tests/test_agent_account_settings_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Member/UpdateMemberLimitWater` | capture-evidence/agent2-returnwater-20261208/maps/update-limitwater-taps-parsed.json<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/UpdateMemberSetting` | capture-evidence/agent-reset-password-20261208/maps/update-setting-payloads.json<br>tests/test_agent_account_lifecycle.py |
| `agent` | `/Member/UpdateOddsGapSetting` | tests/test_agent_account_settings_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Monitor/UpdateOdds` | tests/test_agent_oddslog_write_flow.py<br>tools/verify_agent_oddslog_browser.py<br>capture-evidence/local-verification/agent-oddslog-b11/result.json<br>capture-evidence/agent-oddslog-readonly-20261208/maps/oddslog-readonly-summary.json |
| `agent` | `/Notice/CreateNoticeData` | tools/verify_agent_notice_browser.py<br>capture-evidence/local-verification/agent-notice-browser.json<br>tests/test_agent_notice_write_flow.py |
| `agent` | `/Notice/DeleteNoticeData` | tools/verify_agent_notice_browser.py<br>capture-evidence/local-verification/agent-notice-browser.json<br>tests/test_agent_notice_write_flow.py |
| `agent` | `/Notice/UpdateNoticeData` | tools/verify_agent_notice_browser.py<br>capture-evidence/local-verification/agent-notice-browser.json<br>tests/test_agent_notice_write_flow.py |
| `agent` | `/Operator/CreateOperator` | tests/test_agent_operator_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Operator/CreateOperatorGroup` | tests/test_agent_operator_group_and_game_sort.py |
| `agent` | `/Operator/DeleteOperatorGroup` | tests/test_agent_operator_group_and_game_sort.py |
| `agent` | `/Operator/UpdateOperator` | tests/test_agent_operator_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/Operator/UpdateOperatorGroup` | tests/test_agent_operator_group_and_game_sort.py |
| `agent` | `/Operator/UpdateOperatorPassword` | tests/test_agent_operator_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/SubCompany/CreateSubCompany` | tests/test_agent_subcompany_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/SubCompany/Delete` | tests/test_agent_subcompany_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `agent` | `/SubCompany/UpdateSubCompany` | tests/test_agent_subcompany_write_flow.py<br>capture-evidence/local-verification/agent-batch3-write-flows.json |
| `member` | `/Bet/DoBet` | tests/test_dobet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json<br>tools/verify_member_dobet_browser.py<br>capture-evidence/local-verification/member-dobet-browser.json |
| `member` | `/Member/AddMemberBindingIps` | tests/test_member_settings_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/Member/DeleteMemberBindingIp` | tests/test_member_settings_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/Member/UpdateMemberQuickSelect` | tests/test_member_settings_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/CreateDouble` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/CreateDragon` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/CreateDraw` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/CreatePosition` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json<br>tools/verify_member_waybet_browser.py<br>capture-evidence/local-verification/member-waybet-browser.json |
| `member` | `/WayBet/CreateTrack` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/Delete` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json<br>tools/verify_member_waybet_browser.py<br>capture-evidence/local-verification/member-waybet-browser.json |
| `member` | `/WayBet/SuspendOrRun` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json<br>tools/verify_member_waybet_browser.py<br>capture-evidence/local-verification/member-waybet-browser.json |
| `member` | `/WayBet/SwitchRunStatus` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/UpdateDouble` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/UpdateDragon` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/UpdateDraw` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
| `member` | `/WayBet/UpdatePosition` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json<br>tools/verify_member_waybet_browser.py<br>capture-evidence/local-verification/member-waybet-browser.json |
| `member` | `/WayBet/UpdateTrack` | tests/test_waybet_write_flow.py<br>tools/verify_member_write_flows.py<br>capture-evidence/local-verification/member-write-flows.json |
