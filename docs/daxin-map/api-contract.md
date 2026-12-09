# 大信三端接口契约（后端对接蓝图）

> 自动生成骨架（tools/build_api_contract.py）。状态列：✅sim 已实现 / ⬜静态 mock。
> 逐接口的入参/出参/字段语义从真实证据与 mock 样本补齐中。

## /App/ 组（13 个）

| 端点 | 端 | 写 | sim | 引用数 |
|---|---|---|---|---|
| `/App/GetBetChildList` | member |  | ⬜ | 6 |
| `/App/GetBetDetails` | member |  | ⬜ | 5 |
| `/App/GetDrawResults` | member |  | ⬜ | 10 |
| `/App/GetHistory` | member |  | ⬜ | 15 |
| `/App/GetLatestDrawResult` | member |  | ⬜ | 6 |
| `/App/GetPackageBets` | admin/agent/member |  | ⬜ | 11 |
| `/App/GetPersonalInfo` | member |  | ⬜ | 9 |
| `/App/GetRules` | member |  | ⬜ | 9 |
| `/App/GetStatus` | admin/agent |  | ⬜ | 5 |
| `/App/Index` | admin/agent/member |  | ⬜ | 5 |
| `/App/LogoutSuccess` | member |  | ⬜ | 2 |
| `/App/Rule` | admin/agent |  | ⬜ | 5 |
| `/App/TestSpeed` | admin/agent/member |  | ⬜ | 1 |

## /Bet/ 组（2 个）

| 端点 | 端 | 写 | sim | 引用数 |
|---|---|---|---|---|
| `/Bet/DoBet` | member | 写 | ✅ | 9 |
| `/Bet/GetBetData` | member |  | ✅ | 15 |

## /Member/ 组（61 个）

| 端点 | 端 | 写 | sim | 引用数 |
|---|---|---|---|---|
| `/Member/AcceptAgreement` | member |  | ✅ | 2 |
| `/Member/AddMemberBindingIps` | admin/agent/member | 写 | ✅ | 2 |
| `/Member/ApplyQuickMemberLimitWater` | admin/agent |  | ⬜ | 6 |
| `/Member/BindGaOtpCode` | admin/agent/member |  | ⬜ | 2 |
| `/Member/ChangeJointOdds` | admin/agent |  | ⬜ | 1 |
| `/Member/ChangePassword` | admin/agent/member |  | ✅ | 3 |
| `/Member/CreateMember` | admin/agent | 写 | ✅ | 6 |
| `/Member/DeleteMember` | admin/agent | 写 | ✅ | 1 |
| `/Member/DeleteMemberBindingIp` | admin/agent/member | 写 | ✅ | 2 |
| `/Member/DisableMember` | admin/agent |  | ⬜ | 1 |
| `/Member/DoGaOtpLogin` | admin/agent/member |  | ⬜ | 2 |
| `/Member/DoLogin` | admin/agent/member | 写 | ✅ | 2 |
| `/Member/DoSaveDraw` | admin/agent | 写 | ✅ | 1 |
| `/Member/ExtendPassword` | admin/agent/member |  | ⬜ | 2 |
| `/Member/GetActualHoldRate` | admin/agent |  | ✅ | 1 |
| `/Member/GetAgreement` | member |  | ⬜ | 2 |
| `/Member/GetBetDateDetail` | member |  | ⬜ | 15 |
| `/Member/GetBetDateSummary` | member |  | ⬜ | 15 |
| `/Member/GetBetPeriodSummary` | member |  | ⬜ | 11 |
| `/Member/GetCaptcha` | admin/agent/member |  | ⬜ | 2 |
| `/Member/GetGaQrCode` | admin/agent/member |  | ⬜ | 3 |
| `/Member/GetHoldMoneyDiscount` | admin/agent |  | ✅ | 2 |
| `/Member/GetLimitWaterSetting` | admin/agent | 写 | ⬜ | 6 |
| `/Member/GetLoginLog` | admin/agent |  | ⬜ | 3 |
| `/Member/GetLoginNonce` | admin/agent/member |  | ✅ | 2 |
| `/Member/GetLowerMember` | admin/agent |  | ⬜ | 3 |
| `/Member/GetLowerMemberCount` | admin/agent |  | ⬜ | 6 |
| `/Member/GetManageLog` | admin/agent |  | ⬜ | 3 |
| `/Member/GetMemberList` | admin/agent |  | ⬜ | 5 |
| `/Member/GetMemberQuickLimitWater` | admin/agent |  | ⬜ | 5 |
| `/Member/GetMemberSecurityInfo` | admin/agent |  | ⬜ | 5 |
| `/Member/GetMemberSetting` | admin/agent | 写 | ⬜ | 5 |
| `/Member/GetOddsGapSetting` | admin/agent | 写 | ✅ | 1 |
| `/Member/GetPersonalSettingInfo` | admin/agent | 写 | ⬜ | 5 |
| `/Member/GetQuickSelectBetOddsData` | member |  | ⬜ | 9 |
| `/Member/GetSafeCodeNonce` | admin/agent |  | ⬜ | 1 |
| `/Member/GetSaveDraw` | admin/agent | 写 | ✅ | 1 |
| `/Member/GetSaveDrawLog` | admin/agent | 写 | ⬜ | 2 |
| `/Member/LockMember` | admin/agent | 写 | ⬜ | 1 |
| `/Member/Login` | admin/agent/member |  | ✅ | 4 |
| `/Member/Logout` | admin/agent/member |  | ✅ | 3 |
| `/Member/MemberInfo` | member |  | ✅ | 10 |
| `/Member/PauseMember` | admin/agent |  | ⬜ | 1 |
| `/Member/RecycleBalance` | admin/agent |  | ✅ | 1 |
| `/Member/ResetMemberBindingIp` | admin/agent | 写 | ⬜ | 1 |
| `/Member/ResetMemberBindingOtp` | admin/agent | 写 | ⬜ | 1 |
| `/Member/ResetSafeCode` | admin/agent | 写 | ✅ | 1 |
| `/Member/ResumeDisabledMember` | admin/agent |  | ⬜ | 1 |
| `/Member/ResumeLockedMember` | admin/agent | 写 | ⬜ | 1 |
| `/Member/ResumePausedMember` | admin/agent |  | ⬜ | 1 |
| `/Member/SetCustomAccount` | admin/agent/member | 写 | ✅ | 2 |
| `/Member/SetSafeCode` | admin/agent | 写 | ✅ | 8 |
| `/Member/SkipOtp` | admin/agent/member |  | ✅ | 2 |
| `/Member/SkipSafeCode` | admin/agent |  | ✅ | 8 |
| `/Member/UnCustomAccount` | admin/agent |  | ✅ | 1 |
| `/Member/UpdateActualHoldRate` | admin/agent | 写 | ✅ | 2 |
| `/Member/UpdateHoldMoneyDiscount` | admin/agent | 写 | ✅ | 2 |
| `/Member/UpdateMemberLimitWater` | admin/agent | 写 | ✅ | 6 |
| `/Member/UpdateMemberQuickSelect` | member | 写 | ✅ | 9 |
| `/Member/UpdateMemberSetting` | admin/agent | 写 | ✅ | 6 |
| `/Member/UpdateOddsGapSetting` | admin/agent | 写 | ✅ | 2 |

## /Report/ 组（15 个）

| 端点 | 端 | 写 | sim | 引用数 |
|---|---|---|---|---|
| `/Report/GetCompanyGames` | admin/agent |  | ⬜ | 8 |
| `/Report/GetContributionSummery` | admin/agent |  | ⬜ | 1 |
| `/Report/GetLedgerSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetPeriodData` | admin/agent |  | ⬜ | 10 |
| `/Report/GetReportBetDetail` | admin/agent |  | ⬜ | 10 |
| `/Report/GetReportBetDetailSerial` | admin/agent |  | ⬜ | 10 |
| `/Report/GetReportDiscountBetDetail` | admin/agent |  | ⬜ | 2 |
| `/Report/GetReportDiscountMemberSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetReportDiscountSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetReportLimitDays` | admin/agent |  | ⬜ | 1 |
| `/Report/GetReportMemberSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetReportSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetSellLedgerSummary` | admin/agent |  | ⬜ | 1 |
| `/Report/GetSellReportDetail` | admin/agent |  | ⬜ | 8 |
| `/Report/GetSellReportSummary` | admin/agent |  | ⬜ | 1 |
