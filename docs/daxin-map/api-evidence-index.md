# 接口证据索引（自动生成）

> 生成：`tools/build_api_evidence_index.py`；输入是本地受控目录 `capture-evidence/*/index.jsonl`。
> 本文件不写原站 URL、查询串、cookieless session 或凭据；`body_file` 只是本地证据文件相对路径。用法则：`capture-evidence/<evidence_dir>/<body_file>`。
> `200正文` = status 200 且有本地 body 文件，才是后续脱敏/重放的候选；`write_tap` 只证明写请求发生过，缺请求/响应正文，不能直接当成功契约。

## 总览

- 扫描 `index.jsonl`：159 个；响应行：15540；写操作观测行：36。
- 识别为接口/页面端点：响应 5891，写操作观测 36。
- 接口总表 240 个：有任何证据 108 个；有 200 正文 104 个；完全无证据 132 个。
- 契约底账 140 个：有任何证据 67 个；有 200 正文 65 个；完全无证据 73 个。
- 证据中出现但接口总表未收：6 个（可能是契约缺口、大小写变体或外壳路由，不代表可写成功契约）。

## 控制器前缀覆盖

| 前缀 | 总表接口 | 任何证据 | 200正文 | 写接口200正文/写总数 | 命中观测 | 总表外观察 |
|---|---:|---:|---:|---:|---:|---:|
| `App` | 14 | 12 | 12 | 0/0 | 1491 | 0 |
| `Bet` | 2 | 2 | 2 | 1/1 | 339 | 0 |
| `Company` | 1 | 1 | 0 | 0/0 | 218 | 0 |
| `DrawResult` | 1 | 1 | 1 | 0/0 | 8 | 0 |
| `FollowBet` | 7 | 1 | 1 | 0/3 | 9 | 0 |
| `Games` | 4 | 2 | 2 | 0/1 | 1347 | 0 |
| `H5` | 0 | 0 | 0 | 0/0 | 99 | 5 |
| `Member` | 64 | 39 | 37 | 13/27 | 1453 | 0 |
| `Monitor` | 19 | 6 | 6 | 0/8 | 107 | 0 |
| `Notice` | 8 | 3 | 3 | 1/4 | 528 | 0 |
| `Operator` | 20 | 6 | 6 | 0/13 | 16 | 0 |
| `Period` | 2 | 0 | 0 | 0/2 | 0 | 0 |
| `ProfitReport` | 8 | 3 | 3 | 0/0 | 6 | 0 |
| `Report` | 15 | 6 | 6 | 0/0 | 31 | 0 |
| `SettingBasic` | 2 | 1 | 1 | 0/1 | 8 | 0 |
| `SettingBetLimit` | 2 | 1 | 1 | 0/1 | 8 | 0 |
| `SettingExtra` | 3 | 1 | 1 | 0/2 | 6 | 0 |
| `SettingOddsReduce` | 8 | 2 | 2 | 0/4 | 10 | 0 |
| `SettingOddsWater` | 2 | 1 | 1 | 0/1 | 5 | 0 |
| `SettingSell` | 3 | 1 | 1 | 0/2 | 15 | 0 |
| `SettingSubCompanyOddsReduce` | 2 | 1 | 1 | 0/1 | 19 | 0 |
| `Stat` | 6 | 2 | 2 | 0/4 | 19 | 0 |
| `SubCompany` | 5 | 0 | 0 | 0/3 | 0 | 0 |
| `SystemLog` | 15 | 5 | 4 | 0/0 | 32 | 1 |
| `TradingBackendReport` | 6 | 0 | 0 | 0/0 | 0 | 0 |
| `Url` | 2 | 2 | 2 | 0/0 | 16 | 0 |
| `WayBet` | 19 | 9 | 9 | 2/12 | 137 | 0 |

## 总表接口明细

| 接口 | 端 | 写 | 命中 | 200正文 | 方法 | 状态 | 证据目录数 | 样本目录（最多2个） |
|---|---|---|---:|---:|---|---|---:|---|
| `/App/GetBetChildList` | member |  | 0 | 0 |  |  | 0 |  |
| `/App/GetBetDetails` | member |  | 36 | 35 | GET | 200,302 | 4 | real-member-waybet-2002-cross-period-20261209, real-member-waybet-2001-20261209 |
| `/App/GetDrawResults` | member |  | 48 | 47 | GET | 200,302 | 6 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/App/GetHistory` | member |  | 58 | 57 | GET | 200,302 | 5 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/App/GetLatestDrawResult` | member |  | 230 | 227 | GET | 200,302 | 18 | member14-verify-20261211, member13-verify-20261211 |
| `/App/GetPackageBets` | admin/agent/member |  | 16 | 15 | GET | 200,302 | 7 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/App/GetPersonalInfo` | member |  | 62 | 61 | GET | 200,302 | 7 | line-member-odds-20261210-205255, line-member-odds-20261210-185547 |
| `/App/GetRules` | member |  | 45 | 44 | GET | 200,302 | 5 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/App/GetStatus` | admin/agent |  | 159 | 153 | ?,GET | 200 | 91 | member14-returnwater-resume-20261211, member14-create-rw-20261211 |
| `/App/Index` | admin/agent/member |  | 548 | 297 | ?,GET | 200,302 | 125 | member14-verify-20261211, member13-verify-20261211 |
| `/App/LogoutSuccess` | member |  | 0 | 0 |  |  | 0 |  |
| `/App/Rule` | admin/agent |  | 7 | 7 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/App/Status` |  |  | 140 | 139 | ?,GET | 200 | 91 | member14-returnwater-resume-20261211, member14-create-rw-20261211 |
| `/App/TestSpeed` | admin/agent/member |  | 142 | 141 | POST | 200,302 | 141 | member14-verify-20261211, member13-verify-20261211 |
| `/Bet/DoBet` | member | ✎ | 2 | 2 | POST | 200 | 2 | line-member-bet-20261210-203641, real-member-dobet-2001-20261209 |
| `/Bet/GetBetData` | member |  | 337 | 333 | GET | 200,302 | 24 | member14-verify-20261211, member13-verify-20261211 |
| `/Company/RedirectToGame` |  |  | 218 | 0 | GET | 302 | 115 | member14-verify-20261211, member13-verify-20261211 |
| `/DrawResult/GetResultList` |  |  | 8 | 8 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/FollowBet/AddFollowBetSetting` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/FollowBet/ChangeStatus` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/FollowBet/DeleteFollowBetSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/FollowBet/GetFollowBetDetail` |  |  | 0 | 0 |  |  | 0 |  |
| `/FollowBet/GetFollowBetList` |  |  | 9 | 9 | ?,GET | 200 | 7 | agent-pc-complete2, agent-pc-full |
| `/FollowBet/GetFollowBetLog` |  |  | 0 | 0 |  |  | 0 |  |
| `/FollowBet/UpdateFollowBetSetting` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Games/GetHoldMoney` | admin/agent |  | 869 | 830 | ?,GET | 200,302 | 96 | member14-returnwater-resume-20261211, member14-create-rw-20261211 |
| `/Games/GetOddsChanged` |  |  | 478 | 450 | ?,GET | 200,302 | 96 | member14-returnwater-resume-20261211, member14-create-rw-20261211 |
| `/Games/SetMemberGameSort` | admin/agent/member | ✎ | 0 | 0 |  |  | 0 |  |
| `/Games/UnMemberGameSort` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/AcceptAgreement` | member |  | 26 | 24 | GET | 200 | 25 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/AddMemberBindingIps` | admin/agent/member | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/ApplyQuickMemberLimitWater` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Member/BindGaOtpCode` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/BindOtp` |  | ✎ | 6 | 6 | GET | 200 | 6 | member14-custom-init-20261208, member13-custom-init-20261208 |
| `/Member/ChangeCustomAccount` |  | ✎ | 10 | 10 | GET | 200 | 10 | member14-custom-init-20261208, member13-custom-init-20261208 |
| `/Member/ChangeJointOdds` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Member/ChangePassword` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/CreateMember` | admin/agent | ✎ | 30 | 16 | POST | 200 | 8 | member14-create-rw-20261211, member13-create-rw-20261211 |
| `/Member/DeleteMember` | admin/agent | ✎ | 2 | 0 | POST | 404 | 2 | member12-delete-restore-20261211, member11-delete-restore-20261209 |
| `/Member/DeleteMemberBindingIp` | admin/agent/member | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/DisableMember` | admin/agent |  | 2 | 2 | POST | 200 | 1 | agent2-disable-ops-20261208 |
| `/Member/DoGaOtpLogin` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/DoLogin` | admin/agent/member | ✎ | 152 | 9 | GET | 200,302 | 134 | agent-2300-sensitive-targeted-b1, agent-2300-normal-batch-b1 |
| `/Member/DoSaveDraw` | admin/agent | ✎ | 1 | 1 | POST | 200 | 1 | f6-permission-probe-20261209-122246 |
| `/Member/ExtendPassword` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetActualHoldRate` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetAgreement` | member |  | 24 | 21 | GET | 200,302 | 20 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/GetBetDateDetail` | member |  | 86 | 84 | GET | 200,302 | 5 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/Member/GetBetDateSummary` | member |  | 29 | 28 | GET | 200,302 | 4 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/Member/GetBetPeriodSummary` | member |  | 10 | 9 | GET | 200,302 | 1 | member-pc |
| `/Member/GetCaptcha` | admin/agent/member |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetGaQrCode` | admin/agent/member |  | 6 | 6 | GET | 200 | 6 | member14-custom-init-20261208, member13-custom-init-20261208 |
| `/Member/GetHoldMoneyDiscount` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetLimitWaterSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/GetLoginLog` | admin/agent |  | 1 | 1 | GET | 200 | 1 | agent-system-logs-real-c6-20261209 |
| `/Member/GetLoginNonce` | admin/agent/member |  | 158 | 140 | ?,GET | 200,302 | 140 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/GetLowerMember` | admin/agent |  | 8 | 8 | GET | 200 | 4 | member14-create-rw-20261211, member13-create-rw-20261211 |
| `/Member/GetLowerMemberCount` | admin/agent |  | 28 | 28 | GET | 200 | 19 | member14-create-rw-20261211, member13-create-rw-20261211 |
| `/Member/GetManageLog` | admin/agent |  | 14 | 14 | GET | 200 | 2 | agent-membermanage-log-pages-c6-20261209, agent-system-logs-real-c6-20261209 |
| `/Member/GetMemberBindingIp` |  |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetMemberList` | admin/agent |  | 37 | 34 | GET | 200,404 | 26 | member14-create-rw-20261211, member13-create-rw-20261211 |
| `/Member/GetMemberQuickLimitWater` | admin/agent |  | 23 | 23 | GET | 200 | 19 | member14-returnwater-resume-20261211, member13-returnwater-resume-20261211 |
| `/Member/GetMemberSecurityInfo` | admin/agent |  | 9 | 9 | GET | 200 | 7 | agent-2300-securityInfo-line3, agent-exp-securityinfo |
| `/Member/GetMemberSetting` | admin/agent | ✎ | 33 | 33 | GET | 200 | 23 | member14-create-rw-20261211, member13-create-rw-20261211 |
| `/Member/GetOddsGapSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/GetPersonalSettingInfo` | admin/agent | ✎ | 11 | 11 | GET | 200 | 9 | line-probe-20261210-205202, line-credit-20261210-203451 |
| `/Member/GetQuickSelectBetOddsData` | member |  | 0 | 0 |  |  | 0 |  |
| `/Member/GetSafeCodeNonce` | admin/agent |  | 10 | 10 | GET | 200 | 7 | f6-permission-probe-20261209-122246, agent2-disable-ops-20261208 |
| `/Member/GetSaveDraw` | admin/agent | ✎ | 1 | 1 | GET | 200 | 1 | f6-permission-probe-20261209-122246 |
| `/Member/GetSaveDrawLog` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/LockMember` | admin/agent | ✎ | 4 | 4 | POST | 200 | 2 | agent2-lock-ops-20261208, agent2-lock-success-raw-20261208 |
| `/Member/Login` | admin/agent/member |  | 283 | 146 | ?,GET | 200,302 | 140 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/Logout` | admin/agent/member |  | 124 | 97 | GET,POST | 200,302,404 | 116 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/MemberInfo` | member |  | 254 | 253 | GET | 200,302 | 24 | member14-verify-20261211, member13-verify-20261211 |
| `/Member/PauseMember` | admin/agent |  | 2 | 2 | POST | 200 | 1 | agent2-pause-ops-20261208 |
| `/Member/RecycleBalance` | admin/agent |  | 1 | 1 | POST | 200 | 1 | f6-permission-probe-20261209-122246 |
| `/Member/ResetMemberBindingIp` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/ResetMemberBindingOtp` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/ResetSafeCode` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/ResumeDisabledMember` | admin/agent |  | 1 | 1 | POST | 200 | 1 | agent2-disable-ops-20261208 |
| `/Member/ResumeLockedMember` | admin/agent | ✎ | 2 | 2 | POST | 200 | 1 | agent2-unlock-restore-20261208 |
| `/Member/ResumePausedMember` | admin/agent |  | 1 | 1 | POST | 200 | 1 | agent2-pause-ops-20261208 |
| `/Member/SetCustomAccount` | admin/agent/member | ✎ | 13 | 1 | POST | 200 | 9 | agent3-first-init-20261211, agent4-first-init-20261211 |
| `/Member/SetSafeCode` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/SkipOtp` | admin/agent/member |  | 10 | 0 | POST | 200 | 6 | agent4-first-init-20261211, member11-first-init-20261209 |
| `/Member/SkipSafeCode` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Member/UnCustomAccount` | admin/agent |  | 2 | 2 | POST | 200 | 1 | agent-reset-custom-20261208 |
| `/Member/UpdateActualHoldRate` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/UpdateHoldMoneyDiscount` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/UpdateMemberLimitWater` | admin/agent | ✎ | 31 | 17 | POST | 200 | 9 | member14-returnwater-resume-20261211, member13-returnwater-resume-20261211 |
| `/Member/UpdateMemberQuickSelect` | member | ✎ | 0 | 0 |  |  | 0 |  |
| `/Member/UpdateMemberSetting` | admin/agent | ✎ | 8 | 8 | POST | 200 | 3 | line-credit-20261210-203451, line-setup-20261210-185342 |
| `/Member/UpdateOddsGapSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/ClearQuickOdds` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Monitor/CompanySellHoldMoney` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/ExportBetList` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/GetBetList` |  |  | 6 | 6 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/Monitor/GetIndividualOddsMemberAndLinkageOddsCompany` |  |  | 0 | 0 |  |  | 0 |  |
| `/Monitor/GetLatestOddsChanged` |  |  | 0 | 0 |  |  | 0 |  |
| `/Monitor/GetPageInit` | admin/agent |  | 44 | 44 | GET | 200 | 8 | agent-missing-games-monitor-b1, agent-2300-normal-batch-b3 |
| `/Monitor/GetPageRefresh` | admin/agent |  | 25 | 24 | GET | 200 | 3 | agent-missing-games-monitor-b1 |
| `/Monitor/GetQuickOdds` |  |  | 6 | 6 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/Monitor/GetRealBetList` |  |  | 14 | 14 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/Monitor/GetSellMember` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Monitor/GetSellOddsAndWater` |  |  | 12 | 12 | GET | 200 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/Monitor/ProxySellHoldMoney` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/QuickOddsSwitchGame` |  |  | 0 | 0 |  |  | 0 |  |
| `/Monitor/UpdateMultiOdds` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/UpdateOdds` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/UpdateOddsForMultiSubCompany` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/UpdateQuickOdds` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Monitor/UpdateStatus` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Notice/CreateNoticeData` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Notice/DeleteNoticeData` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Notice/GetCompanies` |  |  | 0 | 0 |  |  | 0 |  |
| `/Notice/GetLatestNotices` | admin/agent/member |  | 310 | 302 | ?,GET | 200,302 | 110 | member14-verify-20261211, member13-verify-20261211 |
| `/Notice/GetNoticeData` | member |  | 0 | 0 |  |  | 0 |  |
| `/Notice/GetNoticeList` |  |  | 1 | 1 | GET | 200 | 1 | agent-notice-readonly-20261209 |
| `/Notice/GetUpdateData` | admin/agent/member | ✎ | 217 | 210 | ?,GET | 200,302 | 110 | member14-verify-20261211, member13-verify-20261211 |
| `/Notice/UpdateNoticeData` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/CreateOperator` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/CreateOperatorGroup` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/DeleteOperatorGroup` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/DisableOperator` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/EnableOperator` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/GetLoginLog` |  |  | 2 | 2 | GET | 200 | 2 | agent-system-logs-real-c6-20261209, agent-operator-readonly-c4c |
| `/Operator/GetOperatorCompanyData` |  |  | 0 | 0 |  |  | 0 |  |
| `/Operator/GetOperatorData` |  |  | 2 | 2 | GET | 200 | 2 | agent-operator-readonly-c4c, agent-operator-readonly-c4b |
| `/Operator/GetOperatorGroupData` |  |  | 1 | 1 | GET | 200 | 1 | agent-operator-group-readonly-c4 |
| `/Operator/GetOperatorGroupList` |  |  | 3 | 3 | GET | 200 | 3 | agent-operator-group-readonly-c4, agent-pc-complete2 |
| `/Operator/GetOperatorList` |  |  | 6 | 5 | GET | 200,302 | 5 | agent-operator-readonly-c4c, agent-operator-readonly-c4b |
| `/Operator/GetPrivilegeList` | admin/agent |  | 2 | 2 | POST | 200 | 1 | agent-operator-group-readonly-c4 |
| `/Operator/ResetMemberBindingIp` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/ResetMemberBindingOtp` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UnlockOperator` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UpdateOperator` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UpdateOperatorCompanyMapping` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UpdateOperatorGroup` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UpdateOperatorGroupMapping` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Operator/UpdateOperatorPassword` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Period/FastClose` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Period/FastOpen` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/ProfitReport/GetInit` |  |  | 1 | 1 | GET | 200 | 1 | agent-profit-report-c1-20261209 |
| `/ProfitReport/GetLedgerSummary` |  |  | 2 | 1 | GET | 200,302 | 1 | agent-profit-report-c1-20261209 |
| `/ProfitReport/GetPeriodData` |  |  | 0 | 0 |  |  | 0 |  |
| `/ProfitReport/GetReportBetDetail` |  |  | 0 | 0 |  |  | 0 |  |
| `/ProfitReport/GetReportDiscountBetDetail` |  |  | 0 | 0 |  |  | 0 |  |
| `/ProfitReport/GetReportMemberSummary` |  |  | 0 | 0 |  |  | 0 |  |
| `/ProfitReport/GetReportSummary` |  |  | 3 | 2 | GET | 200,302 | 1 | agent-profit-report-c1-20261209 |
| `/ProfitReport/GetTradingBackendReportSellDetail` |  |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetCompanyGames` | admin/agent |  | 8 | 8 | ?,GET | 200 | 8 | agent-report-c2-20261209, agent-pc-complete2 |
| `/Report/GetContributionSummery` | admin/agent |  | 2 | 1 | GET | 200,302 | 1 | agent-profit-report-c1-20261209 |
| `/Report/GetLedgerSummary` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetPeriodData` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetReportBetDetail` | admin/agent |  | 2 | 2 | GET | 200 | 2 | line-report-agent2-20261210-204320, line-report-lv1-20261210-204159 |
| `/Report/GetReportBetDetailSerial` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetReportDiscountBetDetail` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetReportDiscountMemberSummary` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetReportDiscountSummary` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetReportLimitDays` | admin/agent |  | 8 | 8 | ?,GET | 200 | 8 | agent-report-c2-20261209, agent-pc-complete2 |
| `/Report/GetReportMemberSummary` | admin/agent |  | 2 | 2 | GET | 200 | 2 | line-report-agent2-20261210-204320, line-report-lv1-20261210-204159 |
| `/Report/GetReportSummary` | admin/agent |  | 9 | 9 | ?,GET | 200 | 5 | line-report-agent2-20261210-204320, line-report-lv1-20261210-204159 |
| `/Report/GetSellLedgerSummary` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetSellReportDetail` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/Report/GetSellReportSummary` | admin/agent |  | 0 | 0 |  |  | 0 |  |
| `/SettingBasic/GetBasicSetting` |  |  | 8 | 8 | GET | 200 | 8 | agent-2300-setting_basic-line4, agent-exp-setting-all9-cooled |
| `/SettingBasic/UpdateBasicSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingBetLimit/GetSetting` |  |  | 8 | 6 | GET | 200 | 8 | agent-2300-betlimit-headless-b1, agent-exp-setting-betlimit |
| `/SettingBetLimit/UpdateSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingExtra/GetExtraSetting` |  |  | 6 | 6 | GET | 200 | 5 | agent-2300-other-sell-route-b1, agent-2202-other-b1 |
| `/SettingExtra/SetSafePassword` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingExtra/UpdateExtraSetting` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/AddIndividualOddsCompany` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/DeleteIndividualOddsCompany` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/GetIndividualOddsCompany` |  |  | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/GetNoIndividualOddsCompany` |  |  | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/GetSettingOddsAutoReduce` |  |  | 5 | 5 | GET | 200 | 5 | agent-2300-sensitive-headless-b1, agent-2202-oddsdrop-b4 |
| `/SettingOddsReduce/GetSettingOddsReduce` |  |  | 5 | 5 | GET | 200 | 5 | agent-2300-sensitive-headless-b1, agent-2202-oddsreduce-b5 |
| `/SettingOddsReduce/UpdateSettingOddsAutoReduce` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingOddsReduce/UpdateSettingOddsReduce` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingOddsWater/GetSettingOdds` |  |  | 5 | 5 | GET | 200 | 5 | agent-2300-sensitive-headless-b1, agent-exp-setting-odds |
| `/SettingOddsWater/UpdateSettingOdds` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingSell/GetSettingSellData` |  |  | 15 | 15 | GET | 200 | 6 | agent-setting-sell-9games-b9, agent-2300-other-sell-route-b1 |
| `/SettingSell/UpdateOneSettingSell` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingSell/UpdateSettingSell` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce` |  |  | 19 | 17 | GET | 200 | 9 | agent-setting-oddsreduce2-9games-b9 |
| `/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Stat/CancelCompanyOuterBet` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Stat/GetBetData` | admin/agent |  | 13 | 13 | ?,GET | 200 | 8 | agent-2001-stat-b10-b4, agent-2300-normal-batch-b3 |
| `/Stat/ReSetOutgoingData` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/Stat/RestoreCompanyOuterBet` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/Stat/SellDetailInitial` |  |  | 6 | 6 | GET | 200 | 6 | agent-2001-stat-b10-b4, agent-2300-normal-batch-b3 |
| `/Stat/UpdateCompanyOuterBet` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SubCompany/CreateSubCompany` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SubCompany/Delete` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SubCompany/GetNoSettingSubCompanies` |  |  | 0 | 0 |  |  | 0 |  |
| `/SubCompany/GetSubCompanyList` |  |  | 0 | 0 |  |  | 0 |  |
| `/SubCompany/UpdateSubCompany` | admin/agent | ✎ | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetAccountLog` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetBonusSettingData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetCategoryPlayTypes` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetDataPeriods` |  |  | 5 | 5 | GET | 200 | 4 | agent-oddslog-readonly-20261208, agent-game-2202-human2 |
| `/SystemLog/GetNoticeLogs` |  |  | 1 | 1 | GET | 200 | 1 | agent-system-logs-real-c6-20261209 |
| `/SystemLog/GetOddsChangeData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetOddsChangeMarquee` |  |  | 6 | 0 | GET | 404 | 6 | agent-2300-normal-batch-b3, agent-game-2202-human2 |
| `/SystemLog/GetOpenChangeData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetPauseChangeData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetPlayTypes` |  |  | 10 | 10 | GET | 200 | 4 | agent-oddslog-readonly-20261208, agent-game-2202-human2 |
| `/SystemLog/GetResultChangeData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetSellOperateData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetSellSettingData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetSystemSettingData` |  |  | 0 | 0 |  |  | 0 |  |
| `/SystemLog/GetSystemSettingTypes` |  |  | 5 | 5 | GET | 200 | 4 | agent-oddslog-readonly-20261208, agent-game-2202-human2 |
| `/TradingBackendReport/GetContributionSummery` |  |  | 0 | 0 |  |  | 0 |  |
| `/TradingBackendReport/GetInit` |  |  | 0 | 0 |  |  | 0 |  |
| `/TradingBackendReport/GetLedgerReport` |  |  | 0 | 0 |  |  | 0 |  |
| `/TradingBackendReport/GetReportBetDetail` |  |  | 0 | 0 |  |  | 0 |  |
| `/TradingBackendReport/GetReportMemberSummary` |  |  | 0 | 0 |  |  | 0 |  |
| `/TradingBackendReport/GetReportSummary` |  |  | 0 | 0 |  |  | 0 |  |
| `/Url/GetUrlList` |  |  | 1 | 1 | POST | 200 | 1 | member-pc |
| `/Url/NetTestGet` | member |  | 15 | 15 | GET,POST | 200 | 4 | h5-visual-real-e5-20261209, h5-visual-real-e5-20261209-run1-partial |
| `/WayBet/CreateDouble` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/CreateDragon` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/CreateDraw` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/CreatePosition` |  | ✎ | 2 | 2 | POST | 200 | 2 | real-member-waybet-2002-cross-period-20261209, real-member-waybet-2001-20261209 |
| `/WayBet/CreateTrack` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/Delete` | member | ✎ | 2 | 2 | POST | 200 | 2 | real-member-waybet-2002-cross-period-20261209, real-member-waybet-2001-20261209 |
| `/WayBet/GetDoubleDetail` |  |  | 10 | 9 | GET | 200,302 | 1 | member-pc |
| `/WayBet/GetDragonDetail` |  |  | 10 | 9 | GET | 200,302 | 1 | member-pc |
| `/WayBet/GetDrawDetail` |  |  | 7 | 7 | GET | 200 | 1 | member-pc |
| `/WayBet/GetPositionDetail` |  |  | 10 | 9 | GET | 200,302 | 1 | member-pc |
| `/WayBet/GetTrackDetail` |  |  | 3 | 3 | GET | 200 | 1 | member-pc |
| `/WayBet/List` | member |  | 89 | 88 | GET | 200,302 | 7 | real-member-waybet-2002-cross-period-20261209, real-member-waybet-2001-20261209 |
| `/WayBet/SuspendOrRun` | member |  | 4 | 4 | POST | 200 | 2 | real-member-waybet-2002-cross-period-20261209, real-member-waybet-2001-20261209 |
| `/WayBet/SwitchRunStatus` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/UpdateDouble` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/UpdateDragon` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/UpdateDraw` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/UpdatePosition` |  | ✎ | 0 | 0 |  |  | 0 |  |
| `/WayBet/UpdateTrack` |  | ✎ | 0 | 0 |  |  | 0 |  |

## 写操作缺口

### 完全无证据

- `/FollowBet/AddFollowBetSetting`
- `/FollowBet/DeleteFollowBetSetting`
- `/FollowBet/UpdateFollowBetSetting`
- `/Games/SetMemberGameSort`
- `/Member/AddMemberBindingIps`
- `/Member/DeleteMemberBindingIp`
- `/Member/GetLimitWaterSetting`
- `/Member/GetOddsGapSetting`
- `/Member/GetSaveDrawLog`
- `/Member/ResetMemberBindingIp`
- `/Member/ResetMemberBindingOtp`
- `/Member/ResetSafeCode`
- `/Member/SetSafeCode`
- `/Member/UpdateActualHoldRate`
- `/Member/UpdateHoldMoneyDiscount`
- `/Member/UpdateMemberQuickSelect`
- `/Member/UpdateOddsGapSetting`
- `/Monitor/CompanySellHoldMoney`
- `/Monitor/ExportBetList`
- `/Monitor/ProxySellHoldMoney`
- `/Monitor/UpdateMultiOdds`
- `/Monitor/UpdateOdds`
- `/Monitor/UpdateOddsForMultiSubCompany`
- `/Monitor/UpdateQuickOdds`
- `/Monitor/UpdateStatus`
- `/Notice/CreateNoticeData`
- `/Notice/DeleteNoticeData`
- `/Notice/UpdateNoticeData`
- `/Operator/CreateOperator`
- `/Operator/CreateOperatorGroup`
- `/Operator/DeleteOperatorGroup`
- `/Operator/DisableOperator`
- `/Operator/EnableOperator`
- `/Operator/ResetMemberBindingIp`
- `/Operator/ResetMemberBindingOtp`
- `/Operator/UnlockOperator`
- `/Operator/UpdateOperator`
- `/Operator/UpdateOperatorCompanyMapping`
- `/Operator/UpdateOperatorGroup`
- `/Operator/UpdateOperatorGroupMapping`
- `/Operator/UpdateOperatorPassword`
- `/Period/FastClose`
- `/Period/FastOpen`
- `/SettingBasic/UpdateBasicSetting`
- `/SettingBetLimit/UpdateSetting`
- `/SettingExtra/SetSafePassword`
- `/SettingExtra/UpdateExtraSetting`
- `/SettingOddsReduce/AddIndividualOddsCompany`
- `/SettingOddsReduce/DeleteIndividualOddsCompany`
- `/SettingOddsReduce/UpdateSettingOddsAutoReduce`
- `/SettingOddsReduce/UpdateSettingOddsReduce`
- `/SettingOddsWater/UpdateSettingOdds`
- `/SettingSell/UpdateOneSettingSell`
- `/SettingSell/UpdateSettingSell`
- `/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce`
- `/Stat/CancelCompanyOuterBet`
- `/Stat/ReSetOutgoingData`
- `/Stat/RestoreCompanyOuterBet`
- `/Stat/UpdateCompanyOuterBet`
- `/SubCompany/CreateSubCompany`
- `/SubCompany/Delete`
- `/SubCompany/UpdateSubCompany`
- `/WayBet/CreateDouble`
- `/WayBet/CreateDragon`
- `/WayBet/CreateDraw`
- `/WayBet/CreateTrack`
- `/WayBet/SwitchRunStatus`
- `/WayBet/UpdateDouble`
- `/WayBet/UpdateDragon`
- `/WayBet/UpdateDraw`
- `/WayBet/UpdatePosition`
- `/WayBet/UpdateTrack`

### 有观测但缺 200 正文（不能直接重放）

- `/Member/DeleteMember`：命中 2，write_tap 0，状态 404

## 总表外观察到的端点

| 观察端点 | 命中 | 200正文 | 方法 | 状态 | 样本目录（最多2个） |
|---|---:|---:|---|---|---|
| `/H5/App/Index` | 69 | 38 | GET | 200,302 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/H5/Member/DoLogin` | 6 | 0 | POST | 200 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/H5/Member/GetAgreement` | 6 | 6 | GET | 200 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/H5/Member/GetLoginNonce` | 6 | 6 | GET | 200 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/H5/Member/Login` | 12 | 6 | GET | 200,302 | h5-visual-real-e5-rule2301-probe, h5-visual-real-e5-20261209 |
| `/SystemLog/GetSubCompanyAdjustOddsData` | 5 | 5 | GET | 200 | agent-oddslog-readonly-20261208, agent-game-2202-human2 |
