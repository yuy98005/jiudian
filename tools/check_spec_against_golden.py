#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档自检：用 docs/data/golden 反算 settlement-spec.md 2.2 的公式，确认规格与真实数据一致。"""
import json
from pathlib import Path
G=Path('/opt/workspaces/other-project/docs/data/golden'); ok=bad=0
def chk(name,got,exp,tol=1e-5):
    global ok,bad
    if abs(got-exp)<=tol: ok+=1
    else: bad+=1; print('FAIL',name,'got',round(got,6),'exp',exp)
t=json.load(open(G/'test-line-20261210.json'))
for b in t['bets']:
    S=b['stake']; O=b['odds']; R=S*(O-1) if b['result']=='赢' else (-S if b['result']=='输' else 0)
    chk(f"{b['bet_id']} 会员结果",R,b['member_result']); wm=b['member_water_rate']*100 if b['member_water_rate']<1 else b['member_water_rate']
    chk(f"{b['bet_id']} 会员退水",S*wm/100,b['member_water'])
    ch={c['who']:c for c in b['chain']}; h={k:float(v['hold'].rstrip('%'))/100 for k,v in ch.items()}; w={k:float(v['line_water'].rstrip('%'))/100 for k,v in ch.items()}
    h['TOP']=1-sum(h.values()); U={'M':1.0}; U['L3']=1-h['L3']; U['L2']=U['L3']-h['L2']; U['L1']=U['L2']-h['L1']
    rate={'M':wm/100,'L3':w['L3'],'L2':w['L2'],'L1':w['L1']}; child={'L3':'M','L2':'L3','L1':'L2'}
    for lv,view in [('L3','L3(二级)'),('L2','L2(一级)'),('L1','L1(公司)')]:
        chk(f"{b['bet_id']} {view} 结果",-h[lv]*R,b['views'][view]['result'],tol=1e-5 if lv!='L1' else 1e-5+5e-6)
        chk(f"{b['bet_id']} {view} 退水",S*(rate[lv]*U[lv]-rate[child[lv]]*U[child[lv]]),b['views'][view]['water'])
r=t['report_rows']['二级看会员']; chk('二级佣金差',12*(0.03865-0.03)*0.5,r['ParentDiffWaterMoney'])
c=json.load(open(G/'company-report-20261210.json'))['rows']; body=[x for x in c if x.get('ChildAccount')]; tot=sum(x['ChildHoldMoneyTurnOver'] for x in body)
for x in body:
    chk('上缴%',x['ChildHoldMoneyTurnOver']/tot,x['ChildHoldMoneyTurnOverRate'],1e-6)
    chk('总盈亏',x['ParentProfitMoney']+x['ParentOddsDiffMoney'],x['ParentTotalProfitMoney'],1e-4)
for b in json.load(open(G/'realtime-shares-20261210.json'))['bets']: chk('实占合计90',sum(s['hold'] for s in b['shares']),90)
print('OK',ok,'FAIL',bad)
