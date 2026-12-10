# 术语表

> 同一个词在大信页面、接口字段、我们的文档里叫法不一，这里统一。写代码、写文档、和用户沟通都用"统一叫法"。

## 层级与角色
| 统一叫法 | 大信页面/接口里的叫法 | 含义 |
|---|---|---|
| 总控 | 总控、总盘口、Level 0；报表里的"控总/后台"字段（TradingBackend*/Backend*） | 最上层，配赔率水位源头、给公司分成。自建后由用户担任 |
| 公司 | 公司、Level 1、bh3577 | 总控之下；自建后也由用户担任 |
| 代理 / 中间商 | 一级~九级代理、Level 2–10 | 报表"中间商可查天数"里的中间商就是代理 |
| 会员 | 会员、Level 11 | 下注的人 |
| 子管理员 | 管理员（cat00…）、Operator | 公司层的操作员，按管理员组授权 |
| 直属会员 | 报表里的"xxx[会员]"虚拟行 | 某代理直接开的会员，报表里挂在一行虚拟行下 |

## 账户与资金
| 统一叫法 | 字段 | 含义 |
|---|---|---|
| 资金模式 | MoneyType | 1 信用（每天重置）/ 2 现金（不重置，可为负） |
| 信用额度 | Amount（信用额度/基本额度） | 给账户的额度上限 |
| 余额 | Balance | 当前可用；现金模式可为负 |
| 可分配额度 | ParentBalance | 上级还能分给下级的额度 |
| 次日信用额度 | NextDayAmount | 次日 06:00 生效的新额度 |
| 最大亏损 | MaxLostMoney / PreAddMaxLose | 亏到上限账户自动变"亏损"状态 |
| 盈利限制 | ProfitLimitRate | 无限制 / 0.5 倍步进 |
| 状态 | IsDisabled / IsPaused / IsLocked / IsMaxLostMoneyLimited | 停用 > 停押 > 锁定 > 亏损 > 启用 |

## 盘口、赔率、退水
| 统一叫法 | 字段 | 含义 |
|---|---|---|
| 盘口 | HandicapId 1–9 = A–I | 会员单选一个；决定成交赔率和满水 |
| A 盘赔率 | Odds（水位设置） | 每个设置玩法组的基准赔率，九盘同字段 |
| 差分 | Gap | 盘口赔率 = A 盘赔率 + 差分（≤0），逐格存 |
| 赔率上限 | SettingOddsWaterLimit.MaxOdds | 每个设置玩法组一个；默认差分按它算 |
| 满水 | ReturnWaterRate（水位设置） | 某盘口的最高退水率 |
| 退水 / 水 | ReturnWaterRate / WaterRate / MemberWaterRate | 不论输赢按下注额返还的比例 |
| 线退水率 | Parents[].WaterRate | 上级给这条线（某一级）的退水率，上下级按它结账 |
| 赚水 / 佣金差 | ParentDiffWaterMoney（{层}佣金差） | 代理给下级的退水低于自己拿到的，差额里属于上级承担的部分归本级 |
| 赔率差 | ParentOddsDiffMoney / EarnOddsDiffMoney | 本级给下级的赔率低于自己拿到的，会员中奖时差额归本级 |
| 设置玩法组 | 水位/限额里的 MarketTypeId（21001…） | 赔率、退水、限额、跳水按它配置 |
| 下注玩法 | GetBetData/注单里的 MarketTypeId（2011…） | 会员页面上的玩法；每个投注项属于一个设置玩法组 |
| 投注项 | BetNo | 具体可下注的选项（如 201107 冠军 7 号） |
| 单注最低/最高 | OneBetMin / OneBetMax | 一注金额范围 |
| 单项最高 | OneItemMax | 同一期同一投注项累计上限 |

## 占成
| 统一叫法 | 字段 | 含义 |
|---|---|---|
| 线总占成 | TotalHoldRate（本级及下级占成权限总和） | 某账户这条线（本人+全部下级）合计最多吃多少成 |
| 上级占成 | HoldSetting[].HoldRate、ParentHoldRateQuick | 上级在某下级这条线上、**每个游戏**吃多少 |
| 实际占成 / 实占 | 实时滚单 Proxies[].HoldRate、逐注 Parents[].HoldRate | 某一注上每一级真实吃的成数；各级合计 100%（含公司、总控） |
| 占余归 | IsCompanyHoldLeft | 没分完的剩余成数归公司还是一级代理 |
| 拦截占成 | IsInterceptHold / InterceptHoldRate | 一级开二级时，从二级线里先截一部分 |
| 上面各级占成之和 | （文档记号 U_k） | 某一级以上所有层实占之和；结算公式要用 |
| 占成上缴 | ChildHoldMoneyTurnOver / ParentHoldMoneyTurnOver | 这条线交给上级的部分 = 下注额 × U |
| 盈亏上缴 | ChildProfitMoneyTurnOver / ParentProfitMoneyTurnOver | 交给上级的输赢（按线退水率算） |
| 上缴(%) | ChildHoldMoneyTurnOverRate | 本行占成上缴 ÷ 全部行合计（贡献占比，不是占成率） |

## 报表
| 统一叫法 | 字段 | 含义 |
|---|---|---|
| 会员奖金 | MemberResultMoney | 会员净输赢（不含本金、不含退水） |
| 会员盈亏 | MemberProfitMoney | 会员奖金 + 会员退水 |
| {层}盈亏 | ParentProfitMoney | 本层占成分担的结果 + 退水 |
| {层}总盈亏 | ParentTotalProfitMoney | {层}盈亏 + {层}赔率差 |
| 总账 / 分类账 | reportType 0 / 1 | 按下级汇总 / 按"[游戏]玩法分类"汇总 |
| 实货 / 虚货 | 即时注单切换 | 按实际占成算 / 按全额算 |

## 控盘
| 统一叫法 | 含义 |
|---|---|
| 封盘 | 开奖前 N 秒自动停止下注（每游戏单独设） |
| 快速开关盘 | 即时注单一键关盘/开盘 |
| 停押 | 账户级停止下注，向下传 |
| 调赔 | 即时注单每个投注项 ± 调整赔率 |
| 快速调赔 | 独立窗口：开盘自动跌、开奖自动跌方案 |
| 自动跳水 | 累计占成到金额自动降赔（后期） |
| 自降赔率 | 两面/遗漏没出降、连出降（后期） |
| 补货 | 占成超阈值的部分补给上级/外部（后期） |
| 跟投 | 按比例用外部站点会员账号正跟/反跟下单，对冲风险 |
