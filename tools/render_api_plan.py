#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/daxin-map/api-contract.json → docs/design/api-plan.md：每个真实接口归到 Go 工作分块（脚本生成，勿手改映射表以外内容）。"""
import json,collections,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; d=json.load(open(ROOT/'docs/data/api-endpoints.json'))
GO=set()
for f in (ROOT/'daxin-server/internal').rglob('*.go'):
    if f.name.endswith('_test.go'): continue
    GO.update(re.findall(r'"(/[A-Za-z]+/[A-Za-z/]+)"',f.read_text(encoding='utf-8',errors='ignore')))
# 前缀 → (模块, 工作分块)
RULES=[(r'^/Bet/(DoBet|GetBetData)',('下注/赔率','W2')),(r'^/Bet/',('下注/赔率','W2')),
 (r'^/App/(GetBetDetails|GetHistory|GetPackageBets|GetBetChildList)',('会员注单/历史','W3/W7')),(r'^/Member/(GetBetDate|GetBetPeriod)',('会员注单/历史','W3/W7')),
 (r'^/App/(GetDrawResults|GetLatestDraw)|^/DrawResult/',('开奖结果','已有/W7')),(r'^/App/GetPersonalInfo|^/App/GetRules|^/App/GetStatus',('会员资讯/规则/状态','W7')),
 (r'^/Report/|^/ProfitReport/|^/TotalReport/|^/TradingBackendReport/',('报表','W4')),
 (r'^/Monitor/(Update|ClearQuickOdds|GetQuickOdds|QuickOddsSwitchGame|GetLatestOddsChanged|GetIndividualOdds)|^/Games/GetOddsChanged|^/SettingOddsReduce/(Add|Delete|Get)(No)?IndividualOdds',('调赔/独立控赔','W5')),(r'^/Monitor/(GetSellOddsAndWater|CompanySellHoldMoney|ProxySellHoldMoney|GetSellMember)|^/Stat/(SellDetailInitial|.*OuterBet|ReSetOutgoingData)',('补货（后期）','后期')),(r'^/Monitor/',('即时注单/实时滚单','W5')),(r'^/Stat/',('盈亏统计/补仓','W5')),
 (r'^/Period/',('快速开关盘','W5')),(r'^/SystemLog/',('操盘记录/日志','W6')),
 (r'^/Setting',('系统设定(水位/限额/跳水/降赔/补货/杂项)','W1/W6')),
 (r'^/Member/(GetMemberQuickLimitWater|UpdateMemberLimitWater|GetMemberSetting|UpdateMemberSetting|CreateMember|GetMemberList|GetLowerMember|DeleteMember)',('账户与开户/退水限额','W6')),
 (r'^/Member/(Login|DoLogin|Logout|SkipOtp|BindOtp|ChangeCustomAccount|SetCustomAccount|ChangePassword|GetSafeCodeNonce|.*SafeCode|.*Otp|.*Ip|.*Binding)',('登录/安全','W6')),
 (r'^/Member/(GetSaveDraw|DoSaveDraw|.*SaveDraw)',('现金存取款','W6')),(r'^/Member/',('账户其他','W6')),
 (r'^/Operator',('子管理员/权限','W6')),(r'^/Notice/',('公告','W6')),(r'^/SubCompany/',('一级代理设置','W6')),
 (r'^/FollowBet/',('跟投','W10')),(r'^/WayBet/',('方式投','W7')),(r'^/Games/',('游戏排序/占成/调赔提示','W7')),(r'^/H5/',('H5 登录/外壳','W7')),(r'^/Company/|^/App/|^/Url/',('外壳/跳转/测速','W7'))]
def cls(ep):
    for pat,v in RULES:
        if re.search(pat,ep): return v
    return ('未归类','?')
by=collections.defaultdict(list)
for e in d['endpoints']:
    m,w=cls(e['endpoint']); by[(w,m)].append(e)
L=['# 接口清单与归属（脚本生成）','','> 来源：`docs/data/api-endpoints.json`（api-contract 140 个 + 真实抓包/前端补充 100 个）。生成：`tools/render_api_plan.py`。',
   '> 原则：Go 按真实接口的路径、参数、字段原样实现，前端不改。粗体表示该路径在本次源码静态扫描中出现，实际注册、实现、自测及验收进度按原工单核实。','',
   f"共 {len(d['endpoints'])} 个，其中写操作 {sum(1 for e in d['endpoints'] if e['write'])} 个；源码静态路径命中 {sum(1 for e in d['endpoints'] if e['endpoint'] in GO)} 个。",'',
   '| 分块 | 模块 | 接口数(写) | 端 | 接口 |','|---|---|---|---|---|']
order=['W1/W6','W2','W3/W7','W4','W5','W6','W7','已有/W7','W10','后期','?']
for key in sorted(by,key=lambda k:(order.index(k[0]) if k[0] in order else 99,k[1])):
    es=by[key]; ends=sorted({x for e in es for x in e['ends']}) or ['?']
    names=', '.join(('**'+e['endpoint']+'**' if e['endpoint'] in GO else e['endpoint'])+('✎' if e['write'] else '') for e in sorted(es,key=lambda e:e['endpoint']))
    L.append(f"| {key[0]} | {key[1]} | {len(es)}({sum(1 for e in es if e['write'])}) | {'/'.join(ends)} | {names} |")
L+=['','✎ = 写操作；**粗体** = 源码静态路径命中。接口进度与阶段出口见 [阶段交付与验收](delivery-workflow.md)。','','补充：契约底账之外，Go 另有自有接口 `/api/auth/*`、`/api/bet/*`、`/api/draw/*`、`/api/admin/*`（内部/联调用）。']
(ROOT/'docs/design/api-plan.md').write_text('\n'.join(L)+'\n',encoding='utf-8')
print(len(L)); print('\n'.join(L[5:9]))
for k,v in by.items():
    if k[0]=='?': print('UNCLASSIFIED',[e['endpoint'] for e in v])
