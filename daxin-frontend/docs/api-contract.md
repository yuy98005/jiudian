# API 契约（接口清单与数据结构）

所有接口返回 `{Status, Data}` JSON：
- Status 1=成功，2=业务提示(Data 为消息)，3=未登录跳登录页，5=需验证码，8=需安全密码，500=错误
- 请求带 cookieless session 前缀 `/(S(xxx))/`（原站机制，mock 已兼容剥离）
- GET/POST 均有；写操作当前一律返回 `{"Status":1,"Data":{}}` 假成功

## 已 mock 接口（mock/data/ 下有真实/手写结构数据）

### 登录与会员
- `/Member/GetLoginNonce` 登录 nonce（RSA 加密用）
- `/Member/DoLogin` 登录（mock 任意账号密码成功）
- `/Member/GetMemberList` 会员列表 — Data.MemberList[]/BalanceGroupSummary/SearchModel
- `/Member/GetLowerMember` 直属下级
- `/Member/GetLowerMemberCount` 下级数量
- `/Member/GetMemberSetting` 会员设置（新增/编辑弹窗数据源）【手写结构】
- `/Member/GetMemberQuickLimitWater` 快速退水【手写结构】
- `/Member/GetMemberSecurityInfo` 安全设置信息
- `/Member/GetPersonalSettingInfo` 个人资讯

### 公告
- `/Notice/GetLatestNotices` 最新公告 — Data.Details[]
- `/Notice/GetUpdateData` 公告更新（轮询）
- `/Notice/GetNoticeList` 公告列表

### 游戏状态
- `/App/GetStatus` 期号状态（状态 iframe）
- `/App/GetPackageBets` 打包投注
- `/App/Rule` 游戏规则
- `/Games/GetHoldMoney` 持仓金额（彩种栏数字）
- `/Games/GetOddsChanged` 赔率变动

### 即时注单 / 盈亏
- `/Monitor/GetPageInit` 注单页初始化 — Data.MainData.{OddsData,TotalStatData,SumMoney,CurrentPeriod}
- `/Monitor/GetPageRefresh` 注单页刷新
- `/Monitor/GetBetList` `/Monitor/GetRealBetList` `/Monitor/GetQuickOdds` `/Monitor/GetSellOddsAndWater`
- `/Stat/GetBetData` 盈亏统计 — Data.Datas/ProxyList/DoubleDragon
- `/Stat/SellDetailInitial` 补货明细

### 开奖 / 操盘
- `/DrawResult/GetResultList` 开奖结果列表
- `/SystemLog/GetOddsChangeData` 操盘记录 — 赔率变动流水
- `/SystemLog/GetSystemSettingTypes` `/SystemLog/GetPlayTypes` `/SystemLog/GetDataPeriods` `/SystemLog/GetAllowAdjustOddsSubcompany`
- `/SystemLog/GetNoticeLogs` 公告日志

### 报表
- `/Report/GetReportLimitDays` `/Report/GetCompanyGames`
- `/TradingBackendReport/GetInit` `/ProfitReport/GetInit`

### 系统设置
- `/SettingBasic/GetBasicSetting` `/SettingBetLimit/GetSetting` `/SettingExtra/GetExtraSetting`
- `/SettingOddsWater/GetSettingOdds` `/SettingSell/GetSettingSellData`
- `/SettingOddsReduce/GetSettingOddsReduce` `/SettingOddsReduce/GetSettingOddsAutoReduce`
- `/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce`

### 管理员 / 代理 / 跟投
- `/Operator/GetOperatorList` `/Operator/GetOperatorGroupList`
- `/SubCompany/GetSubCompanyList`
- `/FollowBet/GetFollowBetList` `/FollowBet/GetFollowBetLog`

## 前端路由（hash）

shell 级（`#!` 前缀）：lastnews / account.parent / operator / operator_group /
subcompany / notice / log / report / trading_backend_report / profit_report /
total_report / followbet.list / followbet.log / password

游戏 iframe 级（菜单 name）：account.list / monitor(.liangm/.1to5/.6to10) /
stat / oddslog / result / setting.* / info / securityInfo / rule

## 模板 ↔ 数据字段对照（重点）

- 公告列表：`Data.Details[]`（NoticeTitle/Content/CreateTime）
- 会员列表：`Data.MemberList[]`（Account/Nickname/BalanceGroupInfo[]/ProxyArray）+ `Data.BalanceGroupSummary[]`
- monitor：`Data.MainData.CurrentPeriod`（期号/倒计时）、`Data.MainData.OddsData[]`（MarketTypeId/Odds）、`Data.MainData.TotalStatData[]`、`Data.TodayProfit`
- stat：`Data.Datas[]`（注数/金额/占成/退水/彩金/赔率）、`Data.ProxyList`、`Data.DoubleDragon`
- 会员设置弹窗：`Data.BalanceGroupSetting[]`/`Data.GameSetting[]`/`Data.CompetitionSetting[]`（占成/额度/水位字段）
